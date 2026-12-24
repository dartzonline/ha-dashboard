"""How busy the computer behind the panel is: processor and memory.

Two views. The machine Home Assistant runs on is read from /proc, which inside the add-on's container
shows that whole (virtual) machine. A computer underneath it, such as the host of a virtual machine,
can only be read if something on it reports: Glances (`glances_url`), or else the Homebridge interface
(`homebridge_url` and a sign-in), both set in the add-on's configuration.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import time
from collections import deque
from pathlib import Path
from typing import Any

import httpx

EVERY_SECONDS = 10.0
KEPT = 180  # half an hour
REUSE = 5.0
SIGN_IN_AGAIN_AFTER = 300.0  # not to lock the account out with a wrong password
TOP = 5


def _cpu_times(proc: Path) -> tuple[float, float] | None:
    """(busy, total) since the machine started."""
    try:
        fields = [float(value) for value in (proc / "stat").read_text().split("\n", 1)[0].split()[1:9]]
        total = sum(fields)
        return total - fields[3] - fields[4], total  # less idle and waiting on the disk
    except (OSError, ValueError, IndexError):
        return None


def _memory(proc: Path) -> dict[str, float] | None:
    try:
        found = {line.split(":")[0]: float(line.split()[1]) * 1024 for line in (proc / "meminfo").read_text().splitlines() if len(line.split()) > 1}
        total, free = found["MemTotal"], found["MemAvailable"]
    except (OSError, ValueError, KeyError, IndexError):
        return None
    return {"total": total, "used": total - free, "percent": round((total - free) / total * 100, 1)} if total else None


def _numbers(proc: Path, name: str, count: int) -> list[float] | None:
    try:
        return [float(value) for value in (proc / name).read_text().split()[:count]]
    except (OSError, ValueError):
        return None


class HostLoad:
    def __init__(self, proc: str = "/proc", disk: str = "/data", url: str | None = None, homebridge: tuple[str, str, str] | None = None) -> None:
        self.proc, self.disk = Path(proc), disk
        self.url = (os.getenv("GLANCES_URL", "") if url is None else url).strip().rstrip("/")
        self.history: deque[tuple[float, float]] = deque(maxlen=KEPT)
        self.cpu: float | None = None
        self._times = _cpu_times(self.proc)
        address, self._user, self._password = homebridge or tuple(os.getenv(f"HOMEBRIDGE_{name}", "") for name in ("URL", "USERNAME", "PASSWORD"))
        self.homebridge_url = address.strip().rstrip("/")
        self._token: str | None = None
        self._refused = -SIGN_IN_AGAIN_AFTER
        self._computer: tuple[float, dict[str, Any]] | None = None
        self._asking = asyncio.Lock()

    def sample(self) -> None:
        before, self._times = self._times, _cpu_times(self.proc)
        if not before or not self._times or self._times[1] <= before[1]:
            return
        self.cpu = round(max(0.0, min(100.0, (self._times[0] - before[0]) / (self._times[1] - before[1]) * 100)), 1)
        if memory := _memory(self.proc):
            self.history.append((self.cpu, memory["percent"]))

    async def run(self) -> None:
        while True:
            await asyncio.sleep(EVERY_SECONDS)
            self.sample()

    def local(self) -> dict[str, Any] | None:
        memory = _memory(self.proc)
        if memory is None:
            return None
        load, up = _numbers(self.proc, "loadavg", 3), _numbers(self.proc, "uptime", 1)
        disk = None
        with contextlib.suppress(OSError):
            usage = shutil.disk_usage(self.disk)
            disk = {"total": usage.total, "used": usage.used, "percent": round(usage.used / usage.total * 100, 1)}
        return {"id": "ha", "name": "Home Assistant", "cpu": self.cpu, "memory": memory, "cores": os.cpu_count(), "load": load,
                "uptime": up[0] if up else None, "disk": disk, "top": [], "history": list(self.history), "error": None}

    async def computer(self, client: httpx.AsyncClient) -> dict[str, Any] | None:
        """The computer under Home Assistant, from whichever of the two is set up."""
        if not (self.url or self.homebridge_url):
            return None
        async with self._asking:
            if self._computer and time.monotonic() - self._computer[0] < REUSE:
                return self._computer[1]
            history = self._computer[1]["history"] if self._computer else []
            found = await (self._ask(client) if self.url else self._ask_homebridge(client))
            # Homebridge keeps its own history; Glances is remembered here.
            if self.url and found["cpu"] is not None and found["memory"]:
                found["history"] = [*history, (found["cpu"], found["memory"]["percent"])][-KEPT:]
            self._computer = (time.monotonic(), found)
            return found

    async def _sign_in(self, client: httpx.AsyncClient) -> str | None:
        """Why it failed, or None with the token kept."""
        if time.monotonic() - self._refused < SIGN_IN_AGAIN_AFTER:
            return "Homebridge refused the sign-in"
        response = await client.post(f"{self.homebridge_url}/api/auth/login", json={"username": self._user, "password": self._password}, timeout=6)
        if response.status_code in (401, 403, 412):
            self._refused = time.monotonic()
            return "Homebridge refused the sign-in"
        response.raise_for_status()
        self._token = response.json()["access_token"]
        return None

    async def _ask_homebridge(self, client: httpx.AsyncClient) -> dict[str, Any]:
        answer = _nothing()

        async def get(name: str) -> httpx.Response:
            return await client.get(f"{self.homebridge_url}/api/status/{name}", headers={"Authorization": f"Bearer {self._token}"}, timeout=6)

        try:
            if not self._token and (refused := await self._sign_in(client)):
                return answer | {"error": refused}
            cpu = await get("cpu")
            if cpu.status_code == 401:  # the token ran out
                self._token = None
                if refused := await self._sign_in(client):
                    return answer | {"error": refused}
                cpu = await get("cpu")
            cpu.raise_for_status()
            ram, uptime = await asyncio.gather(get("ram"), get("uptime"))
            ram.raise_for_status()
            return answer | parse_homebridge(cpu.json(), ram.json(), uptime.json() if uptime.is_success else None)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return answer | {"error": "Homebridge is not answering"}

    async def _ask(self, client: httpx.AsyncClient) -> dict[str, Any]:
        answer = _nothing()

        async def get(version: int, plugin: str) -> Any:
            try:
                response = await client.get(f"{self.url}/api/{version}/{plugin}", timeout=4)
                response.raise_for_status()
                return response.json()
            except (httpx.HTTPError, ValueError):
                return None

        version = 5
        cpu = await get(version, "cpu")
        if cpu is None:
            version = 4
            cpu = await get(version, "cpu")
        if not isinstance(cpu, dict):
            return answer | {"error": "Glances is not answering"}
        memory, load, uptime, disks, processes = await asyncio.gather(*(get(version, name) for name in ("mem", "load", "uptime", "fs", "processlist")))
        return answer | parse_glances(cpu, memory, load, uptime, disks, processes)


def _nothing() -> dict[str, Any]:
    return {"id": "host", "name": "Computer", "cpu": None, "memory": None, "cores": None, "load": None,
            "uptime": None, "disk": None, "temperature": None, "top": [], "history": [], "error": None}


def parse_homebridge(cpu: dict[str, Any], ram: dict[str, Any], uptime: Any) -> dict[str, Any]:
    history, used_history = cpu.get("cpuLoadHistory") or [], ram.get("memoryUsageHistory") or []
    if not history:
        return {"error": "Homebridge has its system readings turned off"}
    memory = ram["mem"]
    used = memory["total"] - memory["available"]
    degrees = (cpu.get("cpuTemperature") or {}).get("main")
    return {
        "cpu": round(cpu["currentLoad"], 1),
        "memory": {"total": memory["total"], "used": used, "percent": round(used / memory["total"] * 100, 1)},
        "temperature": degrees if isinstance(degrees, (int, float)) and degrees > 0 else None,
        "uptime": ((uptime or {}).get("time") or {}).get("uptime"),
        "history": [(round(load, 1), round(share, 1)) for load, share in zip(history[-len(used_history):], used_history[-len(history):])],
    }


def _rows(value: Any) -> list[dict[str, Any]]:
    """Version 4 answers with a list, version 5 wraps it in `data`."""
    rows = value.get("data") if isinstance(value, dict) else value
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _seconds(uptime: Any) -> float | None:
    """ "21 days, 19:52:08" as seconds."""
    if isinstance(uptime, (int, float)):
        return float(uptime)
    try:
        days, _, clock = str(uptime).rpartition(",")
        hours, minutes, seconds = (float(part) for part in clock.strip().split(":"))
        return float(days.split()[0] if days else 0) * 86400 + hours * 3600 + minutes * 60 + seconds
    except ValueError:
        return None


def parse_glances(cpu: dict[str, Any], memory: Any, load: Any, uptime: Any, disks: Any, processes: Any) -> dict[str, Any]:
    found: dict[str, Any] = {"cpu": cpu.get("total"), "cores": cpu.get("cpucore"), "uptime": _seconds(uptime)}
    if isinstance(memory, dict) and memory.get("total"):
        available = memory.get("available")
        used = memory["total"] - available if available is not None else memory.get("used", 0)
        found["memory"] = {"total": memory["total"], "used": used, "percent": memory.get("percent", round(used / memory["total"] * 100, 1))}
    if isinstance(load, dict) and load.get("min1") is not None:
        found["load"] = [load.get("min1"), load.get("min5"), load.get("min15")]
    biggest = max((row for row in _rows(disks) if row.get("size")), key=lambda row: row["size"], default=None)
    if biggest:
        found["disk"] = {"total": biggest["size"], "used": biggest.get("used", 0), "percent": biggest.get("percent")}
    apps: dict[str, list[float]] = {}
    for row in _rows(processes):
        total = apps.setdefault(str(row.get("name") or "?"), [0.0, 0.0])
        total[0] += row.get("cpu_percent") or 0
        total[1] += row.get("memory_percent") or 0
    cores = found["cores"] or 1
    busiest = sorted(apps.items(), key=lambda item: (item[1][0] / cores) + item[1][1], reverse=True)[:TOP]
    found["top"] = [{"name": name, "cpu": round(share[0] / cores, 1), "memory": round(share[1], 1)} for name, share in busiest]
    return found
