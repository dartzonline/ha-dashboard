"""A PIN for the important controls: unlocking a door, opening the garage, the siren, routines and Settings.

The tablet sits on the LAN at :8000 with no login, so the backend is the authority: a PIN kept only
in the browser would stop nobody with a phone and `curl`. What it guards:

* `locks`    -- `lock.unlock` / `lock.open` (and `homeassistant.turn_off`/`toggle` aimed at a lock).
* `garage`   -- opening a garage or gate cover (open, toggle, a position above zero).
* `alarm`    -- sounding a siren, disarming an alarm panel.
* `routines` -- scripts, scenes, Night Mode, Secure the house, running a rule now, and skipping
  or switching all the holiday lights.
* `settings` -- writing the dashboard configuration (`PUT`/`DELETE /api/config`), and adding,
  changing or deleting rules and holiday-light schedules.

Locking a lock and closing the garage are never guarded. With no PIN set nothing changes. In Guest
mode every area is guarded, and leaving Guest mode needs the PIN. The optional child lock guards
every write that comes through here.

The PIN is kept as a salted scrypt hash in `panel-lock.json` in the add-on's data folder, never in
`/api/config`. A correct PIN returns a five-minute unlock token, HMAC-signed with a random secret
kept in the same file; the panel sends it back in the `X-Panel-Unlock` header. "Lock now" bumps an
epoch number, which voids every token handed out so far. Five wrong PINs in a row lock the pad for
a minute, then two, four and so on (an hour at most); the count survives a restart.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .atomic import write_text_atomic
from .storage import data_file

logger = logging.getLogger(__name__)

AREAS = ("locks", "garage", "alarm", "routines", "settings")
DEFAULT_AREAS: dict[str, bool] = {"locks": True, "garage": True, "alarm": True, "routines": False, "settings": True}
HEADER = "X-Panel-Unlock"
TOKEN_TTL_S = 5 * 60
MAX_TRIES = 5
LOCKOUT_BASE_S = 60.0
LOCKOUT_MAX_S = 3600.0
_PIN = re.compile(r"^\d{4,8}$")
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}
_GARAGE_CLASSES = {"garage", "gate"}
_GARAGE_WORDS = ("garage", "gate")


class PinRequired(Exception):
    def __init__(self, area: str) -> None:
        super().__init__(area)
        self.area = area


class WrongPin(Exception):
    def __init__(self, tries_left: int) -> None:
        super().__init__(tries_left)
        self.tries_left = tries_left


class LockedOut(Exception):
    def __init__(self, retry_after: float) -> None:
        super().__init__(retry_after)
        self.retry_after = retry_after


class BadPin(ValueError):
    pass


def _hash(pin: str, salt: bytes) -> bytes:
    return hashlib.scrypt(pin.encode(), salt=salt, **_SCRYPT)


class PanelLock:
    """The stored PIN, its unlock tokens, the wrong-PIN count, and which areas it guards."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time) -> None:
        self.path = path
        self._clock = clock
        self._mutex = threading.Lock()

    # --- storage ----------------------------------------------------------------------

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            data = {}
        return data if isinstance(data, dict) else {}

    def _save(self, data: dict[str, Any]) -> None:
        write_text_atomic(self.path, json.dumps(data))

    def _secret(self, data: dict[str, Any]) -> bytes:
        if not isinstance(data.get("secret"), str):
            data["secret"] = secrets.token_hex(32)
            self._save(data)
        return bytes.fromhex(data["secret"])

    # --- reading ----------------------------------------------------------------------

    def pin_set(self) -> bool:
        data = self._load()
        return isinstance(data.get("hash"), str) and isinstance(data.get("salt"), str)

    def areas(self) -> dict[str, bool]:
        stored = self._load().get("areas")
        stored = stored if isinstance(stored, dict) else {}
        return {area: stored[area] if isinstance(stored.get(area), bool) else default for area, default in DEFAULT_AREAS.items()}

    def child_lock(self) -> bool:
        return self._load().get("childLock") is True

    def locked_out_for(self) -> float:
        until = self._load().get("lockedUntil")
        return max(0.0, float(until) - self._clock()) if isinstance(until, (int, float)) else 0.0

    def token_expires(self, token: str | None) -> float | None:
        """When a token stops working, or None when it is not (or no longer) valid."""
        if not token:
            return None
        data = self._load()
        if not isinstance(data.get("hash"), str):
            return None
        try:
            expires_text, epoch_text, signature = token.split(".")
            expires, epoch = int(expires_text), int(epoch_text)
        except ValueError:
            return None
        expected = hmac.new(self._secret(data), f"{expires}.{epoch}".encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return None
        if epoch != int(data.get("epoch") or 0) or expires <= self._clock():
            return None
        return float(expires)

    def guarded(self, area: str, guest: bool) -> bool:
        """Whether this area needs the PIN right now (always False with no PIN set)."""
        if not self.pin_set():
            return False
        if guest or self.child_lock() or area in ("guest", "panel", "security"):
            return True
        return self.areas().get(area, True)

    def status(self, token: str | None, guest: bool) -> dict[str, Any]:
        expires = self.token_expires(token)
        pin_set = self.pin_set()
        return {
            "pinSet": pin_set,
            "areas": self.areas(),
            "childLock": self.child_lock(),
            "guest": guest,
            "guarded": [area for area in AREAS if self.guarded(area, guest)] if pin_set else [],
            "unlocked": expires is not None,
            "unlockedFor": max(0, round(expires - self._clock())) if expires else 0,
            "lockedOutFor": round(self.locked_out_for()),
            "ttl": TOKEN_TTL_S,
        }

    # --- changing ---------------------------------------------------------------------

    def _token(self, data: dict[str, Any]) -> dict[str, Any]:
        expires = int(self._clock()) + TOKEN_TTL_S
        epoch = int(data.get("epoch") or 0)
        signature = hmac.new(self._secret(data), f"{expires}.{epoch}".encode(), hashlib.sha256).hexdigest()
        return {"token": f"{expires}.{epoch}.{signature}", "expiresIn": TOKEN_TTL_S}

    def _check(self, data: dict[str, Any], pin: str | None) -> None:
        """Raises unless `pin` is the stored PIN; counts the miss and locks the pad after MAX_TRIES."""
        now = self._clock()
        until = data.get("lockedUntil")
        if isinstance(until, (int, float)) and until > now:
            raise LockedOut(until - now)
        if isinstance(pin, str) and _PIN.match(pin) and hmac.compare_digest(_hash(pin, bytes.fromhex(data["salt"])).hex(), data["hash"]):
            data.update(failures=0, lockouts=0, lockedUntil=None)
            self._save(data)
            return
        failures = int(data.get("failures") or 0) + 1
        if failures >= MAX_TRIES:
            lockouts = int(data.get("lockouts") or 0)
            wait = min(LOCKOUT_MAX_S, LOCKOUT_BASE_S * 2**lockouts)
            data.update(failures=0, lockouts=lockouts + 1, lockedUntil=now + wait)
            self._save(data)
            logger.warning("Panel PIN: %d wrong tries, the pad is locked for %ds", MAX_TRIES, wait)
            raise LockedOut(wait)
        data["failures"] = failures
        self._save(data)
        raise WrongPin(MAX_TRIES - failures)

    def verify(self, pin: str | None) -> dict[str, Any]:
        with self._mutex:
            data = self._load()
            if not isinstance(data.get("hash"), str):
                raise BadPin("No PIN is set")
            self._check(data, pin)
            return self._token(data)

    def set_pin(self, pin: str, current: str | None) -> dict[str, Any]:
        if not isinstance(pin, str) or not _PIN.match(pin):
            raise BadPin("The PIN must be 4 to 8 digits")
        with self._mutex:
            data = self._load()
            if isinstance(data.get("hash"), str):
                self._check(data, current)
            salt = secrets.token_bytes(16)
            data.update(salt=salt.hex(), hash=_hash(pin, salt).hex(), epoch=int(data.get("epoch") or 0) + 1, failures=0, lockouts=0, lockedUntil=None)
            self._save(data)
            return self._token(data)

    def remove_pin(self, current: str | None) -> None:
        with self._mutex:
            data = self._load()
            if not isinstance(data.get("hash"), str):
                return
            self._check(data, current)
            for key in ("salt", "hash"):
                data.pop(key, None)
            data.update(epoch=int(data.get("epoch") or 0) + 1, childLock=False)
            self._save(data)

    def save_settings(self, areas: dict[str, bool] | None, child_lock: bool | None) -> None:
        with self._mutex:
            data = self._load()
            if areas is not None:
                data["areas"] = {**self.areas(), **{key: value for key, value in areas.items() if key in DEFAULT_AREAS and isinstance(value, bool)}}
            if child_lock is not None:
                data["childLock"] = child_lock and isinstance(data.get("hash"), str)
            self._save(data)

    def lock_now(self) -> None:
        with self._mutex:
            data = self._load()
            data["epoch"] = int(data.get("epoch") or 0) + 1
            self._save(data)


keeper = PanelLock(data_file("panel-lock.json"))


# --- wiring from main -------------------------------------------------------------------

def _home_mode() -> str:
    return "home"


async def _no_state(_: str) -> dict[str, Any]:
    raise LookupError("no state source")


_mode_source: Callable[[], str] = _home_mode
_state_source: Callable[[str], Awaitable[dict[str, Any]]] = _no_state


def configure(mode: Callable[[], str], state: Callable[[str], Awaitable[dict[str, Any]]]) -> None:
    """Hooks from main: the current home mode, and one entity's state (to tell a garage cover by its class)."""
    global _mode_source, _state_source
    _mode_source, _state_source = mode, state


def _guest() -> bool:
    try:
        return _mode_source() == "guest"
    except Exception:
        logger.warning("Panel PIN: could not read the home mode", exc_info=True)
        return False


def enforce(area: str, token: str | None) -> None:
    if keeper.guarded(area, _guest()) and keeper.token_expires(token) is None:
        raise PinRequired(area)


def require_unlock(area: str) -> Callable[..., None]:
    """A FastAPI dependency: 401 `pin_required` unless this area is open or the request carries a live token."""
    def dependency(x_panel_unlock: str | None = Header(default=None)) -> None:
        enforce(area, x_panel_unlock)
    return dependency


async def pin_required_handler(_: Request, error: Exception) -> JSONResponse:
    area = error.area if isinstance(error, PinRequired) else "panel"
    return JSONResponse({"detail": "pin_required", "area": area}, status_code=401)


# --- which area a service call touches ----------------------------------------------------

def _entity_ids(data: Any) -> list[str] | None:
    """The entity ids a call targets, or None when it targets something wider (an area, a device)."""
    if not isinstance(data, dict):
        return []
    target = data.get("target") if isinstance(data.get("target"), dict) else {}
    found: list[str] = []
    for source in (data, target):
        value = source.get("entity_id")
        if isinstance(value, str):
            found.extend(part.strip() for part in value.split(",") if part.strip())
        elif isinstance(value, list):
            found.extend(str(item) for item in value)
    if not found and any(source.get(key) for source in (data, target) for key in ("area_id", "device_id", "floor_id", "label_id")):
        return None
    return found


async def _is_garage(entity_id: str) -> bool:
    if any(word in entity_id for word in _GARAGE_WORDS):
        return True
    try:
        attributes = (await _state_source(entity_id)).get("attributes") or {}
    except Exception:
        # Unknown is treated as a garage: a blind that needs a PIN for a moment beats a garage that does not.
        return True
    name = str(attributes.get("friendly_name") or "").lower()
    return attributes.get("device_class") in _GARAGE_CLASSES or any(word in name for word in _GARAGE_WORDS)


def _opens_cover(service: str, data: Any) -> bool:
    if service in ("open_cover", "toggle", "open_cover_tilt", "toggle_cover_tilt", "turn_on"):
        return True
    if service == "set_cover_position":
        position = data.get("position") if isinstance(data, dict) else None
        return not (isinstance(position, (int, float)) and position <= 0)
    return False


async def service_area(domain: str, service: str, data: Any, guest: bool = False) -> str | None:
    """The guarded area a service call falls in, or None. Locking and closing are never guarded."""
    entity_ids = _entity_ids(data)
    if domain == "homeassistant":
        # The generic toggles act on whatever entity they are given: judge each by its own domain.
        mapped = {"turn_on": {"cover": "open_cover", "siren": "turn_on", "script": "turn_on", "scene": "turn_on"},
                  "turn_off": {"lock": "unlock"},
                  "toggle": {"lock": "unlock", "cover": "toggle", "siren": "toggle", "script": "toggle"}}.get(service, {})
        areas: list[str] = []
        for entity_id in entity_ids or []:
            inner_domain = entity_id.split(".", 1)[0]
            if inner_domain in mapped:
                area = await service_area(inner_domain, mapped[inner_domain], {"entity_id": entity_id}, guest)
                if area:
                    areas.append(area)
        return areas[0] if areas else None
    if domain == "lock":
        return "locks" if service in ("unlock", "open") else None
    if domain == "cover":
        if not _opens_cover(service, data):
            return None
        if not keeper.guarded("garage", guest):
            return None  # spares a state lookup on every blind when the garage is not guarded
        if entity_ids is None:
            return "garage"
        for entity_id in entity_ids:
            if await _is_garage(entity_id):
                return "garage"
        return None
    if domain == "siren":
        return "alarm" if service in ("turn_on", "toggle") else None
    if domain == "alarm_control_panel":
        return "alarm" if service in ("alarm_disarm", "alarm_trigger") else None
    if domain in ("script", "scene"):
        return None if service == "turn_off" else "routines"
    return None


def _secures(domain: str, service: str, data: Any) -> bool:
    """Locking a lock or closing a cover: never behind the PIN, not even the child lock."""
    if domain == "lock":
        return service == "lock"
    if domain == "cover":
        position = data.get("position") if isinstance(data, dict) else None
        return service in ("close_cover", "stop_cover") or (service == "set_cover_position" and isinstance(position, (int, float)) and position <= 0)
    if domain == "homeassistant":
        entity_ids = _entity_ids(data) or []
        return bool(entity_ids) and all(
            (entity_id.startswith("lock.") and service == "turn_on") or (entity_id.startswith("cover.") and service == "turn_off")
            for entity_id in entity_ids
        )
    return False


async def guard_service(domain: str, service: str, request: Request, x_panel_unlock: str | None = Header(default=None)) -> None:
    """Dependency for `POST /api/services/{domain}/{service}`."""
    if not keeper.pin_set():
        return
    try:
        data = await request.json()
    except ValueError:
        data = None
    guest = _guest()
    area = await service_area(domain, service, data, guest)
    if area is None and keeper.child_lock() and not _secures(domain, service, data):
        area = "panel"
    if area is not None:
        enforce(area, x_panel_unlock)


async def guard_mode_change(request: Request, x_panel_unlock: str | None = Header(default=None)) -> None:
    """Dependency for `POST /api/modes`: leaving Guest mode needs the PIN; with the child lock on, any change does."""
    if not keeper.pin_set():
        return
    try:
        body = await request.json()
    except ValueError:
        body = None
    wanted = body.get("mode") if isinstance(body, dict) else None
    if _guest() and wanted != "guest":
        enforce("guest", x_panel_unlock)
    elif keeper.child_lock():
        enforce("panel", x_panel_unlock)


# --- endpoints ----------------------------------------------------------------------------

router = APIRouter(prefix="/api/pin")


class PinBody(BaseModel):
    pin: str | None = None


class SetPinBody(BaseModel):
    pin: str
    currentPin: str | None = None


class PinSettingsBody(BaseModel):
    areas: dict[str, bool] | None = None
    childLock: bool | None = None


def _refusal(error: Exception) -> JSONResponse:
    if isinstance(error, LockedOut):
        seconds = max(1, round(error.retry_after))
        return JSONResponse({"detail": "locked_out", "retryAfter": seconds}, status_code=429, headers={"Retry-After": str(seconds)})
    if isinstance(error, WrongPin):
        return JSONResponse({"detail": "wrong_pin", "triesLeft": error.tries_left}, status_code=403)
    return JSONResponse({"detail": str(error)}, status_code=422)


_NO_STORE = {"Cache-Control": "no-store"}


@router.get("")
async def pin_status(x_panel_unlock: str | None = Header(default=None)) -> JSONResponse:
    return JSONResponse(keeper.status(x_panel_unlock, _guest()), headers=_NO_STORE)


@router.post("/verify")
async def verify_pin(body: PinBody) -> JSONResponse:
    try:
        return JSONResponse(keeper.verify(body.pin), headers=_NO_STORE)
    except (WrongPin, LockedOut, BadPin) as error:
        return _refusal(error)


@router.put("")
async def set_pin(body: SetPinBody) -> JSONResponse:
    try:
        return JSONResponse(keeper.set_pin(body.pin, body.currentPin), headers=_NO_STORE)
    except (WrongPin, LockedOut, BadPin) as error:
        return _refusal(error)


@router.post("/remove")
async def remove_pin(body: PinBody) -> JSONResponse:
    try:
        keeper.remove_pin(body.pin)
    except (WrongPin, LockedOut, BadPin) as error:
        return _refusal(error)
    return JSONResponse(keeper.status(None, _guest()), headers=_NO_STORE)


@router.put("/settings")
async def save_pin_settings(body: PinSettingsBody, x_panel_unlock: str | None = Header(default=None)) -> JSONResponse:
    # Turning protection off always needs the PIN, whatever the Settings toggle says.
    enforce("security", x_panel_unlock)
    keeper.save_settings(body.areas, body.childLock)
    return JSONResponse(keeper.status(x_panel_unlock, _guest()), headers=_NO_STORE)


@router.post("/lock")
async def lock_now() -> JSONResponse:
    keeper.lock_now()
    return JSONResponse(keeper.status(None, _guest()), headers=_NO_STORE)
