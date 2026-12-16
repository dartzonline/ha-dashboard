"""The notifications inbox and the house log."""

import asyncio
from datetime import date, datetime, timezone

from app import house_log, inbox, notifier

DAY = 86400.0
T0 = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc).timestamp()


def run(coro):
    return asyncio.run(asyncio.wait_for(coro, timeout=5))


# --- Inbox ---------------------------------------------------------------------------------------


def test_same_key_bumps_count_instead_of_adding(tmp_path):
    box = inbox.Inbox(tmp_path / "inbox.json")
    first = box.post("system", "Panel restarted", key="restart", now=T0)
    again = box.post("system", "Panel restarted", key="restart", now=T0 + 60)
    assert len(box.items) == 1
    assert again["id"] == first["id"] and again["count"] == 2 and again["updated"] == T0 + 60
    box.post("system", "Something else", now=T0)
    assert len(box.items) == 2


def test_same_occurrence_only_refreshes_and_done_stays_done(tmp_path):
    box = inbox.Inbox(tmp_path / "inbox.json")
    item = box.post("house watch", "Garage open", "Open 10 min", "critical", "cover.garage", key="g", occurrence="1", now=T0)
    box.post("house watch", "Garage open", "Open 11 min", "critical", "cover.garage", key="g", occurrence="1", now=T0 + 60)
    assert box.items[0]["count"] == 1 and box.items[0]["message"] == "Open 11 min"
    box.mark_done(item["id"], now=T0 + 120)
    box.post("house watch", "Garage open", "Open 12 min", "critical", key="g", occurrence="1", now=T0 + 180)
    assert box.items[0]["doneAt"] == T0 + 120
    # A new occurrence is a repeat: it reopens.
    box.post("house watch", "Garage open", "Open again", "critical", key="g", occurrence="2", now=T0 + 600)
    assert box.items[0]["doneAt"] is None and box.items[0]["count"] == 2


def test_done_listing_counts_and_persistence(tmp_path):
    path = tmp_path / "inbox.json"
    box = inbox.Inbox(path)
    a = box.post("bins", "Bins out tonight", now=T0)
    box.post("house watch", "Freezer warm", severity="critical", now=T0 + 1)
    box.post("phones", "Rain later", severity="warning", now=T0 + 2)
    assert [item["severity"] for item in box.open_items()] == ["critical", "warning", "info"]
    assert box.counts() == {"open": 3, "critical": 1, "banner": 1}
    critical = box.open_items()[0]
    box.acknowledge(critical["id"], now=T0 + 5)
    assert box.counts()["banner"] == 0 and box.counts()["open"] == 3
    box.mark_done(a["id"], now=T0 + 10)
    assert [item["id"] for item in box.done_items()] == [a["id"]]
    assert box.mark_all_done(now=T0 + 20) == 2
    reloaded = inbox.Inbox(path)
    assert reloaded.counts()["open"] == 0 and len(reloaded.done_items()) == 3


def test_retention_keeps_30_days_and_500_items_open_first(tmp_path):
    box = inbox.Inbox(tmp_path / "inbox.json")
    box.post("system", "Old", now=T0 - 31 * DAY)
    box.post("system", "New", now=T0)
    assert [item["title"] for item in box.items] == ["New"]
    keeper = box.post("system", "Still open", now=T0)
    for index in range(inbox.KEEP_ITEMS + 20):
        item = box.post("system", f"n{index}", now=T0 + index + 1)
        box.mark_done(item["id"], now=T0 + index + 1)
    assert len(box.items) == inbox.KEEP_ITEMS
    assert any(item["id"] == keeper["id"] for item in box.items)


def test_house_watch_findings_open_and_close_items(tmp_path):
    box = inbox.Inbox(tmp_path / "inbox.json")
    finding = {"rule": "garage_open", "entityId": "cover.garage", "name": "Garage open", "detail": "Open after dark",
               "severity": "critical", "startedAt": T0 - 600, "endedAt": None}
    info = {**finding, "rule": "x", "severity": "info"}
    inbox.sync_house_watch(box, [finding, info], now=T0)
    inbox.sync_house_watch(box, [{**finding, "startedAt": T0 - 599.4}], now=T0 + 60)
    assert len(box.items) == 1 and box.items[0]["count"] == 1 and box.items[0]["source"] == "house watch"
    inbox.sync_house_watch(box, [{**finding, "endedAt": T0 + 100}], now=T0 + 120)
    assert box.items[0]["doneAt"] == T0 + 120


def test_bins_item_per_pickup_closes_when_out(tmp_path):
    box = inbox.Inbox(tmp_path / "inbox.json")
    evening = {"pickupDate": "2026-12-16", "phase": "evening", "title": "Trash out tonight", "message": "Take the bins out."}
    inbox.sync_bins(box, evening, now=T0)
    inbox.sync_bins(box, evening, now=T0 + 1800)
    assert len(box.items) == 1 and box.items[0]["count"] == 1
    inbox.sync_bins(box, {**evening, "phase": None, "title": None}, now=T0 + 3600)
    assert box.items[0]["doneAt"] == T0 + 3600


def test_phone_messages_are_mirrored(tmp_path, monkeypatch):
    box = inbox.Inbox(tmp_path / "inbox.json")
    monkeypatch.setattr(inbox, "_default", box)

    async def send(message, targets):
        return True

    wrapped = inbox.mirror_sends(send)
    plug = notifier.Message("plug:2026-12-15", "Plug in the car", "Battery at 20%.", tag="home-panel-car")
    assert run(wrapped(plug, ("notify.x",))) is True
    run(wrapped(plug, ("notify.x",)))
    run(wrapped(notifier.Message("watch:garage:cover.g:1", "Garage", "Open", tag="t", critical=True), ()))
    run(wrapped(notifier.Message("test", "Home Panel", "Works", tag="home-panel-test"), ()))
    assert [(item["source"], item["title"], item["count"]) for item in box.items] == [("phones", "Plug in the car", 1)]


# --- House log -----------------------------------------------------------------------------------


def change(entity_id, before, after, **attributes):
    return {"entity_id": entity_id, "old_state": {"state": before, "attributes": attributes},
            "new_state": {"state": after, "attributes": attributes}}


def test_only_meaningful_changes_are_written():
    door = change("binary_sensor.patio_door", "off", "on", device_class="door", friendly_name="Patio door")
    entry = house_log.entry_for(door, T0)
    assert entry is not None and house_log.sentence(entry) == "Patio door opened"
    assert house_log.entry_for(change("binary_sensor.patio_door", "on", "on", device_class="door"), T0) is None
    assert house_log.entry_for(change("sensor.power", "1", "2"), T0) is None
    assert house_log.entry_for(change("binary_sensor.patio_door", "unavailable", "on", device_class="door"), T0) is None
    assert house_log.entry_for(change("binary_sensor.plug", "off", "on", device_class="power"), T0) is None
    assert house_log.entry_for(change("device_tracker.tv", "home", "not_home", source_type="router"), T0) is None
    phone = house_log.entry_for(change("device_tracker.phone", "not_home", "home", source_type="gps", friendly_name="Alex's phone"), T0)
    assert phone is not None and house_log.sentence(phone) == "Alex's phone came home"
    assert house_log.entry_for(change("media_player.tv", "playing", "paused"), T0) is None
    assert house_log.entry_for(change("cover.garage", "closed", "opening"), T0) is None
    assert house_log.entry_for(change("light.master_bedroom_hatch_8dd788_clock_display", "off", "on"), T0) is None
    climate = house_log.entry_for(change("climate.main", "heat", "cool", friendly_name="Thermostat"), T0)
    assert climate is not None and house_log.sentence(climate) == "Thermostat set to cool"


def test_write_query_last_and_search(tmp_path):
    log = house_log.HouseLog(tmp_path / "log", lambda: timezone.utc)
    log.record(change("binary_sensor.patio_door", "off", "on", device_class="door", friendly_name="Patio door"), T0 - DAY)
    log.record(change("binary_sensor.patio_door", "on", "off", device_class="door", friendly_name="Patio door"), T0 - DAY + 60)
    log.record(change("lock.front", "locked", "unlocked", friendly_name="Front door"), T0)
    log.record(change("light.kitchen", "off", "on", friendly_name="Kitchen"), T0 + 5)
    assert (tmp_path / "log" / "2026-12-14.jsonl").exists() and (tmp_path / "log" / "2026-12-15.jsonl").exists()

    today = log.query(date(2026, 12, 15))
    assert [row["e"] for row in today] == ["light.kitchen", "lock.front"]
    assert [row["e"] for row in log.query(date(2026, 12, 15), kinds=house_log.FILTERS["locks"])] == ["lock.front"]
    assert [row["s"] for row in log.query(text="patio")] == ["off", "on"]
    assert len(log.query(domain="binary_sensor", limit=1)) == 1
    last_open = log.last("binary_sensor.patio_door", "on")
    assert last_open is not None and last_open["t"] == round(T0 - DAY, 1)
    assert log.last("binary_sensor.nothing") is None
    assert log.days() == ["2026-12-15", "2026-12-14"]
    assert house_log.public(today[0], timezone.utc)["text"] == "Kitchen turned on"


def test_torn_lines_are_skipped_and_old_days_pruned(tmp_path):
    folder = tmp_path / "log"
    log = house_log.HouseLog(folder, lambda: timezone.utc)
    folder.mkdir()
    (folder / "2026-09-01.jsonl").write_text("{}\n")
    (folder / "2026-10-01.jsonl").write_text('{"t":1,"e":"light.a","n":"A","k":"light","f":"off","s":"on"}\n{"t":2,"e":"li')
    (folder / "notes.jsonl").write_text("")
    assert log.prune(date(2026, 12, 15)) == ["2026-09-01.jsonl"]
    assert [row["e"] for row in log.query(date(2026, 10, 1))] == ["light.a"]


def test_background_task_records_from_the_bridge(tmp_path):
    log = house_log.HouseLog(tmp_path / "log", lambda: timezone.utc)

    class Bridge:
        def __init__(self):
            self.queue: asyncio.Queue = asyncio.Queue()
            self.left = False

        def subscribe(self):
            return self.queue

        def unsubscribe(self, queue):
            self.left = True

    async def scenario():
        bridge = Bridge()
        task = asyncio.create_task(house_log.run(bridge, log))
        await bridge.queue.put({"type": "bridge", "connected": True})
        await bridge.queue.put({"type": "event", "event": {"event_type": "state_changed",
                                "data": change("lock.front", "locked", "unlocked", friendly_name="Front door")}})
        for _ in range(50):
            await asyncio.sleep(0.01)
            if log.query(text="front"):
                break
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        return bridge.left

    assert run(scenario()) is True
    assert [house_log.sentence(row) for row in log.query(text="front")] == ["Front door unlocked"]


def test_api_endpoints(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    box = inbox.Inbox(tmp_path / "inbox.json")
    log = house_log.HouseLog(tmp_path / "log", lambda: timezone.utc)
    monkeypatch.setattr(inbox, "_default", box)
    monkeypatch.setattr(house_log, "_default", log)
    monkeypatch.setattr(house_log, "_zone", timezone.utc)
    critical = box.post("house watch", "Freezer warm", severity="critical")
    box.post("bins", "Bins out tonight")
    log.record(change("lock.front", "locked", "unlocked", friendly_name="Front door"))
    client = TestClient(app)

    count = client.get("/api/inbox/count").json()
    assert count["open"] == 2 and count["banner"] == 1 and count["bannerItems"][0]["title"] == "Freezer warm"
    assert client.post(f"/api/inbox/{critical['id']}/ack").json()["counts"]["banner"] == 0
    assert client.post(f"/api/inbox/{critical['id']}/done").json()["item"]["doneAt"] is not None
    assert client.post("/api/inbox/nope/done").status_code == 404
    listing = client.get("/api/inbox").json()
    assert [item["title"] for item in listing["open"]] == ["Bins out tonight"]
    assert client.post("/api/inbox/done-all").json()["counts"]["open"] == 0

    events = client.get("/api/log", params={"filter": "locks"}).json()
    assert [event["text"] for event in events["events"]] == ["Front door unlocked"]
    assert client.get("/api/log", params={"day": "bad"}).status_code == 400
    assert client.get("/api/log/last", params={"entity": "lock.front", "state": "unlocked"}).json()["event"]["entityId"] == "lock.front"
