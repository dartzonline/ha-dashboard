"""Processor and memory readings, from /proc and from Glances."""

import asyncio

import httpx

from app import host_load


def proc(tmp_path, busy, idle):
    (tmp_path / "stat").write_text(f"cpu  {busy} 0 0 {idle} 0 0 0 0 0 0\ncpu0 1 2 3\n")
    (tmp_path / "meminfo").write_text("MemTotal: 8000 kB\nMemFree: 100 kB\nMemAvailable: 2000 kB\n")
    (tmp_path / "loadavg").write_text("0.50 0.40 0.30 1/200 99\n")
    (tmp_path / "uptime").write_text("3600.5 100.0\n")


def test_the_machine_is_read_from_proc(tmp_path):
    proc(tmp_path, 100, 900)
    reader = host_load.HostLoad(str(tmp_path), str(tmp_path), url="")
    assert reader.local()["cpu"] is None  # nothing to compare with yet
    proc(tmp_path, 130, 970)
    reader.sample()
    shown = reader.local()
    assert (shown["cpu"], shown["memory"]["percent"], shown["load"], shown["uptime"]) == (30.0, 75.0, [0.5, 0.4, 0.3], 3600.5)
    assert shown["history"] == [(30.0, 75.0)]


def test_no_proc_means_no_machine(tmp_path):
    assert host_load.HostLoad(str(tmp_path), str(tmp_path), url="").local() is None


def glances(version):
    wrap = (lambda rows: {"data": rows}) if version == 5 else (lambda rows: rows)
    answers = {
        "cpu": {"total": 42.0, "cpucore": 4},
        "mem": {"total": 100, "available": 40, "percent": 60.0},
        "load": {"min1": 1.0, "min5": 0.5, "min15": 0.2},
        "uptime": "2 days, 1:00:00",
        "fs": wrap([{"size": 10, "used": 1, "percent": 10.0}, {"size": 100, "used": 55, "percent": 55.0}]),
        "processlist": wrap([{"name": "plex", "cpu_percent": 80, "memory_percent": 5}, {"name": "plex", "cpu_percent": 40, "memory_percent": 5}, {"name": "sh", "cpu_percent": 0, "memory_percent": 0.1}]),
    }

    def handle(request):
        _, _, asked, plugin = request.url.path.split("/")
        return httpx.Response(200, json=answers[plugin]) if int(asked) == version else httpx.Response(404)

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


def test_both_glances_versions_are_understood():
    for version in (4, 5):
        reader = host_load.HostLoad("/nowhere", url="http://computer:61208/")
        found = asyncio.run(reader.computer(glances(version)))
        assert (found["cpu"], found["memory"]["used"], found["disk"]["percent"], found["uptime"]) == (42.0, 60, 55.0, 176400.0)
        assert found["top"][0] == {"name": "plex", "cpu": 30.0, "memory": 10.0}
        assert found["history"] == [(42.0, 60.0)]


def test_a_silent_computer_says_so_and_no_address_means_none():
    silent = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(500)))
    assert asyncio.run(host_load.HostLoad(url="http://x").computer(silent))["error"] == "Glances is not answering"
    assert asyncio.run(host_load.HostLoad(url="", homebridge=("", "", "")).computer(silent)) is None


def homebridge(password, seen):
    answers = {
        "cpu": {"currentLoad": 12.34, "cpuLoadHistory": [10, 12.34], "cpuTemperature": {"main": 48}},
        "ram": {"mem": {"total": 100, "available": 25}, "memoryUsageHistory": [74, 75]},
        "uptime": {"time": {"uptime": 7200}},
    }

    def handle(request):
        seen.append(request.url.path)
        if request.url.path == "/api/auth/login":
            return httpx.Response(201, json={"access_token": "t"}) if password in request.content.decode() else httpx.Response(403)
        assert request.headers["authorization"] == "Bearer t"
        return httpx.Response(200, json=answers[request.url.path.rsplit("/", 1)[1]])

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


def test_homebridge_is_signed_in_to_and_read():
    reader = host_load.HostLoad(url="", homebridge=("http://computer:8581/", "panel", "right"))
    found = asyncio.run(reader.computer(homebridge("right", [])))
    assert (found["cpu"], found["memory"]["percent"], found["temperature"], found["uptime"], found["error"]) == (12.3, 75.0, 48, 7200, None)
    assert found["history"] == [(10, 74), (12.3, 75)]


def test_a_refused_sign_in_is_not_repeated_at_once():
    seen: list[str] = []
    reader = host_load.HostLoad(url="", homebridge=("http://computer:8581", "panel", "wrong"))
    client = homebridge("right", seen)
    for _ in range(3):
        reader._computer = None
        assert asyncio.run(reader.computer(client))["error"] == "Homebridge refused the sign-in"
    assert seen == ["/api/auth/login"]
