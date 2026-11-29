from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import sqlite3
from threading import Barrier
from zoneinfo import ZoneInfo

import pytest

import app
import store


class Clock(datetime):
    instant = datetime(2026, 11, 29, 8, tzinfo=timezone.utc)

    @classmethod
    def now(cls, tz=None):
        return cls.instant.astimezone(tz) if tz else cls.instant.astimezone().replace(tzinfo=None)


@pytest.fixture
def clock(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "fiction.sqlite3")
    monkeypatch.setenv("NOTES_TIMEZONE", "Europe/London")
    monkeypatch.setattr(app, "TZ", ZoneInfo("Europe/London"))
    monkeypatch.setattr(store, "datetime", Clock)
    monkeypatch.setattr(app, "datetime", Clock)
    monkeypatch.setattr(Clock, "instant", datetime(2026, 11, 29, 8, tzinfo=timezone.utc))
    return Clock


def reminder(due, repeat):
    note = store.save_note(None, "Water the fern", "", "", "green")
    store.set_reminder(note, due, repeat)
    return note, store.get_note(note)["reminder"]["id"]


@pytest.mark.parametrize("repeat,due,now,expected", [
    ("daily", "2026-11-29T09:00Z", "2026-11-29T08:00Z", "2026-11-30T09:00Z"),
    ("weekly", "2026-11-30T09:00Z", "2026-11-29T08:00Z", "2026-12-07T09:00Z"),
    ("weekly", "2026-11-02T09:00Z", "2026-11-23T09:00Z", "2026-11-30T09:00Z"),
    ("daily", "2026-03-28T09:00Z", "2026-03-28T09:00Z", "2026-03-29T08:00Z"),
    ("weekly", "2026-10-18T08:00Z", "2026-10-18T08:00Z", "2026-10-25T09:00Z"),
    ("monthly", "2026-01-31T09:00Z", "2026-01-30T08:00Z", "2026-02-28T09:00Z"),
    # Keep the existing month-end clamp when skipping several past occurrences.
    ("monthly", "2026-01-31T09:00Z", "2026-02-28T09:00Z", "2026-03-28T09:00Z"),
])
def test_rollover_consumes_one_and_skips_missed(clock, repeat, due, now, expected):
    clock.instant = datetime.fromisoformat(now)
    note, rid = reminder(due, repeat)
    store.reminder_action(rid, "done")
    assert datetime.fromisoformat(store.get_note(note)["reminder"]["due_at"]) == datetime.fromisoformat(expected)


def test_snooze_then_edit_and_done_on_dashboard(clock):
    c = app.create_app({"TESTING": True, "SECRET_KEY": "fixture"}).test_client()
    c.get("/")
    with c.session_transaction() as session:
        csrf = session["csrf_token"]

    def post(path, **fields):
        result = c.post(path, data={"csrf_token": csrf, **fields}, follow_redirects=True)
        assert result.status_code == 200
        return result.get_data(as_text=True)

    page = post("/quick-reminder", title="Water the fern", preset="custom", custom_due="2026-11-29T09:00", recurrence="daily")
    assert "2026-11-29 09:00" in page
    note = store.list_notes()[0]
    rid = note["reminder"]["id"]
    clock.instant = datetime.fromisoformat("2026-11-29T09:03:47Z")
    assert "2026-11-29 09:13" in post(f"/reminders/{rid}/snooze", minutes=10)
    assert "2026-11-29 10:03" in post(f"/reminders/{rid}/snooze", minutes=60)
    assert not store.due_reminders("2026-11-29T10:03:46+00:00")
    assert [r["id"] for r in store.due_reminders("2026-11-29T10:03:47+00:00")] == [rid]
    post(f"/notes/{note['id']}/edit", title="Water both ferns", due_at="2026-11-29T10:03", recurrence="daily")
    assert store.get_note(note["id"])["reminder"]["id"] == rid
    assert "2026-11-30 09:00" in post(f"/reminders/{rid}/done")
    assert "2026-11-30 09:00" in post(f"/reminders/{rid}/done")
    assert len(c.get("/export.json").get_json()["reminders"]) == 2
    # An intentional schedule change still takes effect.
    post(f"/notes/{note['id']}/edit", title="Water both ferns", due_at="2026-12-01T11:15", recurrence="weekly")
    edited = store.get_note(note["id"])["reminder"]
    assert "2026-12-08 11:15" in post(f"/reminders/{edited['id']}/done")


def test_legacy_schema_upgrades_once_and_preserves_saved_time(clock):
    with sqlite3.connect(store.DB_PATH) as db:
        db.execute("""CREATE TABLE reminders (id INTEGER PRIMARY KEY, note_id INTEGER NOT NULL,
                    due_at TEXT NOT NULL, recurrence TEXT NOT NULL DEFAULT 'none',
                    status TEXT NOT NULL DEFAULT 'pending', notified_at TEXT, created_at TEXT NOT NULL)""")
        db.execute("""INSERT INTO reminders VALUES (4, 1, '2026-11-29T09:00:00+00:00',
                    'daily','pending',NULL,'2026-11-01T08:00:00+00:00')""")
    # Simulate the web process and worker making their first connections together.
    barrier = Barrier(2)
    def open_db(_):
        barrier.wait(timeout=5)
        with store.connect() as db:
            return [r["name"] for r in db.execute("PRAGMA table_info(reminders)")].count("scheduled_at")
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(open_db, range(2))) == [1, 1]
    note = store.save_note(None, "Legacy fixture", "", "", "blue")
    store.reminder_action(4, "snooze", "2026-11-29T12:00:00+00:00")
    store.reminder_action(4, "done")
    assert store.get_note(note)["reminder"]["due_at"] == "2026-11-30T09:00:00+00:00"


def test_simultaneous_done_creates_exactly_one_successor(clock):
    note, rid = reminder("2026-11-29T09:00:00+00:00", "daily")
    barrier = Barrier(2)
    def done(_):
        barrier.wait(timeout=5)
        store.reminder_action(rid, "done")
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(done, range(2)))
    statuses = [r["status"] for r in store.export_data()["reminders"] if r["note_id"] == note]
    assert statuses == ["done", "pending"]


def test_stale_actions_leave_closed_rows_unchanged_and_one_off_stays_done(clock):
    note, rid = reminder("2026-11-29T09:00:00+00:00", "daily")
    store.set_reminder(note, "2026-11-29T12:00:00+00:00", "none")
    replacement = store.get_note(note)["reminder"]["id"]
    store.reminder_action(rid, "done")
    store.reminder_action(replacement, "done")
    store.reminder_action(replacement, "cancel")
    assert [(r["status"], r["recurrence"]) for r in store.export_data()["reminders"]] == [("replaced", "daily"), ("done", "none")]
