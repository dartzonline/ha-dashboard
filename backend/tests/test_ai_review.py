"""The AI review: the facts it is built from, what may leave the house, Gemini's answers, the schedule."""

import asyncio
import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import ai_facts, ai_review

ZONE = ZoneInfo("America/Chicago")
TODAY = date(2026, 12, 21)
NOW = datetime(2026, 12, 21, 9, 0, tzinfo=ZONE)
SETTINGS = ai_review.Settings(api_key="secret-key", models=("gemini-test",), daily_limit=20, weekday=6, hour=18)


def at(day: int, hour: int = 0, minute: int = 0) -> float:
    return datetime(2026, 12, day, hour, minute, tzinfo=ZONE).timestamp()


def entity(entity_id: str, state: str = "on", **attributes) -> dict:
    return {"entity_id": entity_id, "state": state, "attributes": attributes}


def stat_rows(values: list[float], key: str = "mean") -> list[dict]:
    """Daily rows ending yesterday."""
    start = TODAY - timedelta(days=len(values))
    return [{"start": datetime.combine(start + timedelta(days=i), datetime.min.time(), ZONE).timestamp() * 1000, key: value} for i, value in enumerate(values)]


FACT = {"id": "f1", "name": "Fridge", "measure": "times opened per day", "unit": "/day", "kind": "activity", "current": 30, "previous": 20, "changePct": 50, "daily": [30] * 7, "daysCovered": 7}
ANSWER = {
    "headline": "The fridge had a busy week", "summary": "More opens than last week.",
    "observations": [{"title": "Fridge opened more", "detail": "30 a day, up from 20.", "tone": "change", "facts": ["f1"]}],
    "suggestions": [{"title": "Check the door seal"}],
}


class TestRedaction:
    STATES = [entity("person.priya_rao", "home", friendly_name="Priya Rao")]

    def test_people_addresses_and_identifiers_are_removed_from_names(self):
        clean = ai_facts.Redactor(self.STATES).clean
        assert clean("Priya's Lamp") == "Lamp"
        assert clean("smarthub usage 1234567890 12 Oak Hill Trail") == "Smarthub usage"
        assert clean("Plug a1:b2:c3:d4:e5:f6 desk") == "Plug desk"
        assert clean("Hatch 8dd788 Night Light") == "Hatch Night Light"
        assert clean("Refrigerator Refrigerator Door") == "Refrigerator Door"

    def test_personal_devices_are_left_out_entirely(self):
        states = self.STATES + [
            entity("sensor.iphone_steps", "900", friendly_name="iPhone steps", state_class="measurement", unit_of_measurement="steps"),
            entity("sensor.priya_s_sleep", "7", friendly_name="Sleep", state_class="measurement", unit_of_measurement="h"),
            entity("device_tracker.tablet", "home"), entity("light.porch", friendly_name="Porch"),
        ]
        redactor = ai_facts.Redactor(states)
        assert ai_facts.pick_sensors(states, {}, redactor, None) == {}
        assert list(ai_facts.pick_switching(states, {}, redactor)) == ["light.porch"]
        assert ai_facts.snapshot(states, {}, redactor) == ["Porch: on"]

    def test_the_utility_meter_is_named_by_us_not_by_its_address(self):
        meter = "sensor.smarthub_monthly_usage_12_oak_hill_trail"
        states = [entity(meter, "900", friendly_name="smarthub 12 oak hill trail", device_class="energy", state_class="total_increasing", unit_of_measurement="kWh")]
        redactor = ai_facts.Redactor(states)
        assert ai_facts.whole_home_meter(states, None) == meter
        assert ai_facts.pick_sensors(states, {}, redactor, meter)[meter]["label"] == "Whole-home electricity"
        assert ai_facts.snapshot(states, {}, redactor) == []

    def test_settings_and_hidden_entities_are_skipped(self):
        states = [entity("light.a", friendly_name="A"), entity("light.b", friendly_name="B")]
        registry = {"light.a": {"category": "config"}, "light.b": {"category": None, "hidden": False, "disabled": False}}
        assert list(ai_facts.pick_switching(states, registry, ai_facts.Redactor(states))) == ["light.b"]


class TestDayCounts:
    def test_counts_switch_ons_and_splits_minutes_at_midnight(self):
        points = [(at(18), "off"), (at(18, 23, 30), "on"), (at(19, 0, 30), "off"), (at(20, 8), "on"), (at(20, 8, 10), "off")]
        assert ai_facts.day_counts(points, {"on"}, ZONE, TODAY) == {"2026-12-18": [1, 30.0], "2026-12-19": [0, 30.0], "2026-12-20": [1, 10.0]}

    def test_coming_back_online_is_not_a_switch_on(self):
        points = [(at(19), "on"), (at(19, 5), "unavailable"), (at(19, 6), "on"), (at(19, 7), "off")]
        assert ai_facts.day_counts(points, {"on"}, ZONE, TODAY)["2026-12-19"] == [0, 360.0]

    def test_days_spent_offline_or_before_the_history_are_not_quiet_days(self):
        points = [(at(18), "unavailable"), (at(19, 12), "off"), (at(20, 9), "on"), (at(20, 10), "off")]
        assert list(ai_facts.day_counts(points, {"on"}, ZONE, TODAY)) == ["2026-12-20"]


class TestCompare:
    def test_compares_finished_days_only(self):
        days = {TODAY - timedelta(days=back): (20.0 if back > 7 else 30.0) for back in range(1, 15)} | {TODAY: 999.0}
        result = ai_facts.compare(days, TODAY, 7)
        assert (result["current"], result["previous"], result["changePct"]) == (30.0, 20.0, 50)
        assert result["daily"] == [30.0] * 7

    def test_too_little_history_gives_no_comparison_rather_than_a_wrong_one(self):
        days = {TODAY - timedelta(days=back): 5.0 for back in range(1, 10)}
        assert ai_facts.compare(days, TODAY, 7)["previous"] is None
        assert ai_facts.compare({TODAY - timedelta(days=1): 5.0}, TODAY, 7) is None

    def test_a_frozen_sensor_becomes_a_note_not_a_trend(self):
        spec = {"label": "Attic", "unit": "°F", "scale": 1.0, "counter": False, "monthly": False}
        sensors = {"sensor.attic": spec, "sensor.den": {**spec, "label": "Den"}}
        stats = {"sensor.attic": stat_rows([70, 71, 72, 70, 71, 72, 70, 50, 48.9, 48.9, 48.9, 48.9, 48.9]), "sensor.den": stat_rows([70, 71, 72, 73, 74])}
        live, notes = ai_facts.split_frozen(sensors, stats, ZONE, TODAY)
        assert list(live) == ["sensor.den"]
        assert "Attic" in notes[0] and "Den" not in notes[0]

    def test_archive_outlives_the_recorder_and_survives_a_restart(self, tmp_path):
        archive = ai_facts.DailyArchive(tmp_path / "days.json")
        assert archive.needs(TODAY)
        archive.merge({"light.a": {"2026-12-20": [3, 40.0], "2026-05-01": [1, 1.0]}}, TODAY)
        again = ai_facts.DailyArchive(tmp_path / "days.json")
        assert not again.needs(TODAY)
        assert again.series("light.a", 0) == {date(2026, 12, 20): 3}


class TestAnswer:
    def test_an_observation_must_cite_a_real_fact(self):
        made_up = {"title": "Ghost", "detail": "Not in the data.", "tone": "change", "facts": ["f99"]}
        checked = ai_review.check_answer({**ANSWER, "observations": [made_up, *ANSWER["observations"]]}, {"f1"})
        assert [item["title"] for item in checked["observations"]] == ["Fridge opened more"]
        with pytest.raises(ai_review.ReviewError):
            ai_review.check_answer({**ANSWER, "observations": [made_up]}, {"f1"})

    def test_long_text_and_unknown_tones_are_tamed(self):
        item = {"title": "T " * 90, "detail": "word " * 200, "tone": "rant", "facts": ["f1", "f1"]}
        got = ai_review.check_answer({**ANSWER, "observations": [item] * 9}, {"f1"})["observations"]
        assert len(got) == 5 and got[0]["tone"] == "pattern" and got[0]["facts"] == ["f1"] and len(got[0]["detail"]) <= 110


def gemini(handler):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await ai_review.ask_gemini(client, SETTINGS, "gemini-test", "prompt")
    return asyncio.run(go())


class TestGemini:
    def test_request_shape_and_reading_the_answer(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen.update(url=str(request.url), key=request.headers["x-goog-api-key"], body=json.loads(request.content))
            return httpx.Response(200, json={"status": "completed", "steps": [
                {"type": "thought"}, {"type": "model_output", "content": [{"type": "text", "text": json.dumps(ANSWER)}]}]})

        assert gemini(handler) == ANSWER
        assert seen["key"] == "secret-key" and "secret-key" not in seen["url"]
        assert seen["body"]["store"] is False and seen["body"]["model"] == "gemini-test"
        assert seen["body"]["response_format"]["schema"] == ai_review.SCHEMA

    @pytest.mark.parametrize("response, words, retry", [
        (httpx.Response(400, json=[{"error": {"status": "INVALID_ARGUMENT", "details": [{"reason": "API_KEY_INVALID"}]}}]), "API key", False),
        (httpx.Response(404, json={"error": {"code": "not_found"}}), "gemini-test", False),
        (httpx.Response(429, text="slow down"), "limit", True),
        (httpx.Response(503, text=""), "busy", True),
        (httpx.Response(200, json={"status": "incomplete", "steps": []}), "cut short", True),
        (httpx.Response(200, json={"status": "completed", "steps": []}), "could not be read", True),
        (httpx.Response(200, text="<html>"), "could not be read", True),
    ])
    def test_failures_are_said_in_words(self, response, words, retry):
        with pytest.raises(ai_review.ReviewError, match=words) as caught:
            gemini(lambda _: response)
        assert caught.value.retry is retry and "secret-key" not in str(caught.value)


class TestSchedule:
    def test_weekly_and_monthly_due_times(self):
        assert ai_review.last_due("week", NOW, SETTINGS) == datetime(2026, 12, 20, 18, tzinfo=ZONE)
        assert ai_review.next_due("week", NOW, SETTINGS) == datetime(2026, 12, 27, 18, tzinfo=ZONE)
        before = datetime(2026, 12, 20, 17, 59, tzinfo=ZONE)
        assert ai_review.last_due("week", before, SETTINGS) == datetime(2026, 12, 13, 18, tzinfo=ZONE)
        assert ai_review.last_due("month", NOW, SETTINGS) == datetime(2026, 12, 1, 18, tzinfo=ZONE)
        assert ai_review.next_due("month", NOW, SETTINGS) == datetime(2027, 1, 1, 18, tzinfo=ZONE)
        assert ai_review.last_due("month", datetime(2027, 1, 1, 9, tzinfo=ZONE), SETTINGS) == datetime(2026, 12, 1, 18, tzinfo=ZONE)

    def test_settings_fall_back_when_the_options_are_nonsense(self, monkeypatch):
        for key, value in {"AI_REVIEW_DAY": "someday", "AI_REVIEW_HOUR": "99", "GEMINI_MODEL": "bad model/../x", "GEMINI_API_KEY": " k "}.items():
            monkeypatch.setenv(key, value)
        assert ai_review.load_settings() == ai_review.Settings("k", ai_review.DEFAULT_MODELS, 20, 6, 18)


@pytest.fixture
def house(tmp_path, monkeypatch):
    """A Reviewer whose Gemini is scripted: `replies` holds answers or errors, in order."""
    calls = {"gathered": [], "archived": 0, "announced": [], "replies": [], "prompts": []}

    async def gather(kind, today, zone):
        calls["gathered"].append(kind)
        return ai_review.Gathered([FACT], ["Garage open"], ["Porch: on"] if kind == "now" else [])

    async def archive(today, zone):
        calls["archived"] += 1

    async def zone():
        return ZONE

    async def ask(client, settings, model, prompt):
        calls["prompts"].append(prompt)
        reply = calls["replies"].pop(0) if calls["replies"] else ANSWER
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(ai_review, "ask_gemini", ask)
    key = {"settings": SETTINGS}
    sources = ai_review.Sources(gather=gather, archive=archive, get_zone=zone, get_client=lambda: None, announce=calls["announced"].append)
    build = lambda: ai_review.Reviewer(tmp_path / "reviews.json", sources, settings=lambda: key["settings"])  # noqa: E731
    return build, calls, key


class TestReviewer:
    def test_writes_each_scheduled_review_once_and_announces_it(self, house):
        build, calls, _ = house
        reviewer = build()
        asyncio.run(reviewer.tick(NOW, ZONE))
        asyncio.run(reviewer.tick(NOW + timedelta(minutes=5), ZONE))
        asyncio.run(build().tick(NOW + timedelta(hours=1), ZONE))  # and not again after a restart
        # Sunday's weekly review is caught up on Monday; the 1st of the month was too long ago.
        assert calls["gathered"] == ["week"] and len(calls["announced"]) == 1
        report = build().latest("week")
        assert (report["from"], report["to"]) == ("2026-12-14", "2026-12-20")
        assert report["facts"] == {"f1": FACT}

    def test_next_weeks_review_is_told_what_the_last_one_said(self, house):
        build, calls, _ = house
        reviewer = build()
        asyncio.run(reviewer.tick(NOW, ZONE))
        asyncio.run(reviewer.tick(NOW + timedelta(days=7), ZONE))
        assert "PREVIOUS REVIEW" not in calls["prompts"][0] and "The fridge had a busy week" in calls["prompts"][1]

    def test_failures_back_off_then_recover(self, house):
        build, calls, _ = house
        calls["replies"] = [ai_review.ReviewError("Gemini is having trouble right now.")]
        reviewer = build()
        asyncio.run(reviewer.tick(NOW, ZONE))
        assert reviewer.error["message"] == "Gemini is having trouble right now." and reviewer.running is None
        asyncio.run(reviewer.tick(NOW + timedelta(minutes=30), ZONE))
        assert len(calls["gathered"]) == 1
        asyncio.run(reviewer.tick(NOW + timedelta(minutes=61), ZONE))
        assert reviewer.error is None and reviewer.latest("week")

    def test_gives_up_after_five_tries(self, house):
        build, calls, _ = house
        calls["replies"] = [ai_review.ReviewError("no")] * 20
        reviewer = build()
        for hour in range(60):
            asyncio.run(reviewer.tick(NOW + timedelta(hours=hour), ZONE))
        assert len(calls["gathered"]) == ai_review.MAX_ATTEMPTS

    def test_an_unexpected_crash_is_contained(self, house):
        build, calls, _ = house
        calls["replies"] = [KeyError("boom")]
        reviewer = build()
        asyncio.run(reviewer.tick(NOW, ZONE))
        assert reviewer.running is None and "boom" not in reviewer.error["message"]

    def test_without_a_key_history_is_still_archived_and_nothing_is_sent(self, house):
        build, calls, key = house
        key["settings"] = ai_review.Settings("", ("m",), 20, 6, 18)
        asyncio.run(build().tick(NOW, ZONE))
        assert calls["archived"] == 1 and calls["gathered"] == []

    def test_on_demand_is_single_flight_and_leaves_requests_for_the_schedule(self, house):
        build, _, key = house
        key["settings"] = ai_review.Settings("k", ("m",), 5, 6, 18)
        reviewer = build()

        async def go():
            await reviewer.request("now")
            with pytest.raises(ai_review.ReviewError, match="already"):
                await reviewer.request("week")
            await reviewer._task
            await reviewer.request("now")
            await reviewer._task
            with pytest.raises(ai_review.ReviewError, match="used up"):
                await reviewer.request("now")

        asyncio.run(go())
        assert reviewer.latest("now")["deviceCount"] == 1 and build().quota.left("m", 5) == 3

    def test_api_never_returns_the_key(self, house):
        build, _, key = house
        reviewer = build()
        app = FastAPI()
        app.include_router(ai_review.build_router(reviewer, []))
        asyncio.run(reviewer.tick(NOW, ZONE))
        with TestClient(app) as client:
            body = client.get("/api/ai-review")
            assert body.json()["configured"] is True and "secret-key" not in body.text
            report_id = body.json()["history"][0]["id"]
            assert client.get(f"/api/ai-review/{report_id}").json()["headline"] == ANSWER["headline"]
            assert client.get("/api/ai-review/nope").status_code == 404
            assert client.post("/api/ai-review/run", json={"kind": "year"}).status_code == 422
            key["settings"] = ai_review.Settings("", ("m",), 20, 6, 18)
            assert client.post("/api/ai-review/run", json={"kind": "now"}).status_code == 409


def ask_any_with(monkeypatch, answers, models=("one", "two"), daily=20):
    """Runs `ask_any` against scripted answers per model; returns the result, who was asked, and the quota."""
    clock = [1_800_000_000.0]
    asked: list[str] = []
    quota = ai_review.ai_quota.Quota(lambda: clock[0])

    async def ask(_client, _settings, model, _prompt):
        asked.append(model)
        outcome = answers[model].pop(0) if answers[model] else {"headline": "ok"}
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def sleep(seconds):
        clock[0] += seconds

    monkeypatch.setattr(ai_review, "ask_gemini", ask)
    monkeypatch.setattr(ai_review.asyncio, "sleep", sleep)
    settings = ai_review.Settings("k", models, daily, 6, 18)
    return (lambda: asyncio.run(ai_review.ask_any(None, settings, quota, "p"))), asked, quota


def stopped(why):
    return ai_review.ReviewError(why, why=why)


def test_a_spent_or_busy_model_hands_over_to_the_next(monkeypatch):
    run, asked, quota = ask_any_with(monkeypatch, {"one": [stopped("spent")], "two": [stopped("busy"), {"headline": "two"}]})
    assert run() == ("two", {"headline": "two"}) and asked == ["one", "two", "two"]
    assert quota.left("one", 20) == 0 and quota.left("two", 20) == 18
    assert run()[0] == "two"  # still spent for the rest of the day


def test_a_refused_key_stops_at_once_and_an_outage_stops_in_the_end(monkeypatch):
    run, asked, _ = ask_any_with(monkeypatch, {"one": [ai_review.ReviewError("bad key", retry=False)], "two": []})
    with pytest.raises(ai_review.ReviewError, match="bad key"):
        run()
    assert asked == ["one"]
    run, asked, _ = ask_any_with(monkeypatch, {"one": [stopped("busy")] * 9, "two": [stopped("busy")] * 9})
    with pytest.raises(ai_review.ReviewError, match="busy"):
        run()
    assert len(asked) == ai_review.MAX_REQUESTS


def test_no_request_is_sent_once_every_model_is_used_up(monkeypatch):
    run, asked, _ = ask_any_with(monkeypatch, {"one": [], "two": []}, daily=1)
    assert [run()[0], run()[0]] == ["one", "two"]
    with pytest.raises(ai_review.ReviewError, match="used up"):
        run()
    assert asked == ["one", "two"]


def test_the_count_resets_at_midnight_pacific_and_survives_a_restart():
    clock = [datetime(2026, 12, 21, 23, 50, tzinfo=ai_review.ai_quota.PACIFIC).timestamp()]
    quota = ai_review.ai_quota.Quota(lambda: clock[0])
    for _ in range(5):
        quota.sent("one")
    assert quota.wait("one") == 60 and quota.pick(("one", "two"), 20) == ("two", 0.0)
    again = ai_review.ai_quota.Quota(lambda: clock[0])
    again.load(json.loads(json.dumps(quota.dump())))
    assert again.report(("one",), 20)["models"] == [{"model": "one", "used": 5, "limit": 20, "left": 15}]
    clock[0] += 11 * 60
    assert again.left("one", 20) == 20


def test_traffic_is_not_called_speed_and_long_times_are_hours() -> None:
    assert ai_facts._in_words("Router Download speed", "KiB/s")[0] == "Router Download traffic"
    assert ai_facts._in_words("Wind speed", "km/h") == ("Wind speed", "average")
    row = {"current": 720, "previous": None, "daily": [720, None], "unit": "min/day"}
    assert ai_facts._in_hours(row) == {"current": 12, "previous": None, "daily": [12, None], "unit": "h/day"}
    assert ai_facts._in_hours({**row, "current": 45})["unit"] == "min/day"
