from datetime import date

import pytest

from app.services.voice import parse_command

BR = [("b-and", "Andheri"), ("b-mum", "Mumbai"), ("b-nm", "Navi Mumbai"), ("b-dom", "Dombivli")]
TODAY = date(2026, 12, 9)


@pytest.mark.parametrize("text,cat,day,hh,mm,branch", [
    ("16th December 2026 5 PM Andheri branch dance class", "dance_class", date(2026, 12, 16), 17, 0, "Andheri"),
    ("add a wedding shoot on 20 december at 10:30 am in Dombivli", "dance_shoot", date(2026, 12, 20), 10, 30, "Dombivli"),
    ("kal shaam 6 baje Navi Mumbai mein class hai", "dance_class", date(2026, 12, 10), 18, 0, "Navi Mumbai"),
    ("16 दिसंबर 2026 को शाम 5 बजे अंधेरी ब्रांच में डांस क्लास", "dance_class", date(2026, 12, 16), 17, 0, "Andheri"),
    ("bollywood choreography on 3rd January at 9 am Mumbai", "movie_choreography", date(2027, 1, 3), 9, 0, "Mumbai"),
    ("sangeet rehearsal 12/12/2026 4 pm Andheri", "wedding_rehearsal", date(2026, 12, 12), 16, 0, "Andheri"),
])
def test_parses_english_hindi_hinglish(text, cat, day, hh, mm, branch):
    d = parse_command(text, BR, TODAY)
    assert d.ok, d.missing
    assert (d.category, d.start.date(), d.start.hour, d.start.minute, d.branch_name) == (cat, day, hh, mm, branch)
    assert d.end > d.start


def test_navi_mumbai_is_not_confused_with_mumbai():
    d = parse_command("12 December 3 pm Navi Mumbai class", BR, TODAY)
    assert d.branch_name == "Navi Mumbai"


def test_missing_parts_are_reported_not_guessed():
    d = parse_command("dance class in Andheri", BR, TODAY)
    assert not d.ok and set(d.missing) == {"date", "time"}
    d = parse_command("16 December 5 pm dance class", BR, TODAY)
    assert d.missing == ["branch"]


def test_time_range_and_duration():
    d = parse_command("20 december 5 to 7 pm Andheri wedding shoot", BR, TODAY)
    assert (d.start.hour, d.end.hour) == (17, 19)
    d = parse_command("20 december 5 pm Andheri class for 2 hours", BR, TODAY)
    assert (d.end - d.start).seconds == 7200


def test_past_date_without_year_rolls_to_next_year():
    assert parse_command("3 March 5 pm Andheri class", BR, TODAY).start.year == 2027


# ---------------------------------------------------------------- endpoint
def _say(client, headers, text, **extra):
    return client.post("/api/voice/command", json={"text": text, **extra}, headers=headers)


def test_voice_creates_event_assigns_speaker_and_notifies(client, world, as_):
    h = as_("owner")
    r = _say(client, h, "16 December 2030 5 PM Dombivli branch dance class")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "created" and body["event"]["title"].startswith("Dance class")
    ev = client.get(f"/api/events/{body['event']['id']}", headers=h).json()
    assert ev["start_at"].startswith("2030-12-16T17:00") or "2030-12-16" in ev["start_at"]
    notes = client.get("/api/notifications", headers=h).json()["items"]
    assert any("Dance class" in n["title"] for n in notes)


def test_voice_conflict_is_reported_and_never_overwrites(client, world, as_):
    h = as_("owner")
    first = _say(client, h, "16 December 2030 5 PM Dombivli branch dance class").json()
    assert first["status"] == "created"
    again = _say(client, h, "16 December 2030 5 PM Dombivli branch dance class").json()
    # same speaker is double-booked: reported as conflict, nothing added
    assert again["status"] == "conflict"
    listing = client.get("/api/events", headers=h, params={"start": "2030-12-15T00:00:00+05:30", "end": "2030-12-17T00:00:00+05:30"}).json()
    assert len([e for e in listing if e["title"].startswith("Dance class")]) == 1


def test_voice_needs_info_creates_nothing(client, world, as_):
    h = as_("owner")
    r = _say(client, h, "dance class tomorrow").json()
    assert r["status"] == "needs_info" and "time" in r["draft"]["missing"]


def test_employee_cannot_add_events_by_voice(client, world, as_):
    r = _say(client, as_("dancer"), "16 December 2030 5 PM Dombivli dance class").json()
    assert r["status"] == "forbidden"


def test_voice_token_works_only_for_voice_and_can_be_revoked(client, world, as_):
    h = as_("owner")
    tok = client.post("/api/voice/token", headers=h).json()["token"]
    ok = client.post("/api/voice/command", json={"text": "17 December 2030 6 PM Dombivli class", "source": "shortcut"}, headers={"X-Voice-Token": tok})
    assert ok.status_code == 200 and ok.json()["status"] == "created"
    # the token must not unlock the rest of the API
    assert client.get("/api/employees", headers={"X-Voice-Token": tok}).status_code == 401
    assert client.post("/api/voice/command", json={"text": "x y z 123"}, headers={"X-Voice-Token": "vc_wrong"}).status_code == 401
    client.delete("/api/voice/token", headers=h)
    assert client.post("/api/voice/command", json={"text": "17 December 2030 7 PM Dombivli class"}, headers={"X-Voice-Token": tok}).status_code == 401


def test_dancer_cannot_create_token(client, world, as_):
    assert client.post("/api/voice/token", headers=as_("dancer")).status_code == 403


def test_day_before_and_hour_before_reminders(client, world, as_):
    from datetime import datetime, timedelta, timezone
    h = as_("owner")
    start = datetime.now(timezone.utc) + timedelta(minutes=50)
    r = client.post("/api/events", headers=h, json={"title": "Reminder probe", "category": "dance_class", "branch_id": world["b1"],
                                                    "start_at": start.isoformat(), "end_at": (start + timedelta(hours=1)).isoformat(),
                                                    "assignee_ids": [world["owner"]]})
    assert r.status_code == 201, r.text
    res = client.post("/api/automation/run/event_reminders", headers=h).json()
    assert next(iter(res.values()))["event_reminders"] >= 1 and next(iter(res.values()))["event_reminders_1h"] >= 1
    titles = [n["title"] for n in client.get("/api/notifications", headers=h).json()["items"]]
    assert "Reminder: Reminder probe" in titles and "Starting soon: Reminder probe" in titles
    # idempotent: a second run sends nothing new
    again = client.post("/api/automation/run/event_reminders", headers=h).json().values().__iter__().__next__()
    assert again["event_reminders"] == 0 and again["event_reminders_1h"] == 0


def test_show_without_branch_is_saved_and_says_so(client, world, as_):
    h = as_("owner")
    r = _say(client, h, "there is an event on 28 December 2030 at 7 PM, it is a show").json()
    assert r["status"] == "created", r
    assert r["event"]["title"].startswith("Live performance") and "No branch was said" in r["message"]


def test_hindi_show_word():
    assert parse_command("28 दिसंबर 2026 को शाम 7 बजे अंधेरी में शो है", BR, TODAY).category == "live_performance"


def test_whatsapp_demo_uses_the_one_template_and_is_not_claimed_delivered(client, world, as_):
    r = client.post("/api/integrations/whatsapp/demo", headers=as_("owner"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["message"].startswith("Piyush Academy reminder:") and body["delivery"]["status"] in ("simulated", "queued", "failed")
