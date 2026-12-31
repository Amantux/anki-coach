import datetime as dt
import pathlib
import sys
import threading

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "server"))
import coach as C  # noqa: E402

from anki import AnkiError  # noqa: E402

WEAK = {"word": "朋友", "pinyin": ["péng you"], "meanings": ["friend"]}


class FakeAnki:
    due, new, done, days = 5, 3, 0, [["2026-01-04", 9], ["2026-01-03", 9]]

    def refresh(self, force=False):
        pass

    def call(self, action, **p):
        return {"findCards": list(range(self.due)), "deckNamesAndIds": {"A": 1, "A::B": 2}, "getDeckStats": {
            "1": {"deck_id": 1, "new_count": self.new}, "2": {"deck_id": 2, "new_count": self.new}},
            "getNumCardsReviewedToday": self.done, "getNumCardsReviewedByDay": self.days}[action]


@pytest.fixture
def coach(tmp_path, monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Paris")
    monkeypatch.setattr(C.D, "weak_words", lambda *a, **k: {"words": [WEAK]})
    c = C.Coach(FakeAnki(), threading.Lock(), tmp_path)
    c.hook = "http://ha/api/webhook/hidden"
    c.sent, c.real_send = [], c.send
    c.send = lambda body: c.sent.append(body) or 1
    c.at = lambda text: setattr(c, "now", lambda: dt.datetime.fromisoformat(f"2026-01-{text}").replace(tzinfo=c.zone))
    return c


def test_each_time_nudges_once(coach):
    for t in ("05 12:29", "05 12:30", "05 12:31", "05 19:29", "05 19:30", "05 23:00"):
        coach.at(t)
        coach.tick()
    first, last = coach.sent
    assert first["message"] == "5 cards to review and 3 new, about 2 min. Do you still know 朋友?"
    assert first["answer"] == "péng you: friend"
    assert last["title"] == "Keep your 2-day streak"


@pytest.mark.parametrize("due,new,done,nudged", [(0, 3, 0, True), (0, 3, 4, False), (0, 0, 0, False), (2, 0, 9, True)])
def test_no_nudge_without_work(coach, due, new, done, nudged):
    coach.anki.due, coach.anki.new, coach.anki.done = due, new, done
    coach.at("05 12:30")
    coach.tick()
    assert bool(coach.sent) is nudged


def test_a_nudge_is_taken_back_once_the_cards_are_done(coach):
    coach.at("05 12:30")
    coach.tick()
    coach.looked -= C.LOOK_AGAIN + 1
    coach.tick()
    assert len(coach.sent) == 1                 # not done yet
    coach.anki.due, coach.anki.done = 0, 5
    coach.looked -= C.LOOK_AGAIN + 1
    coach.tick()
    coach.looked -= C.LOOK_AGAIN + 1
    coach.tick()
    assert [m["kind"] for m in coach.sent] == ["nudge", "done"]


def test_a_missed_time_is_dropped_and_off_and_quiet_hold(coach):
    coach.at("05 13:30")
    coach.tick()
    coach.change(on=False)
    coach.at("05 19:30")
    coach.tick()
    coach.change(on=True, quiet_days=2)
    for t in ("06 12:30", "06 19:30"):
        coach.at(t)
        coach.tick()
    assert not coach.sent
    coach.at("07 12:30")
    coach.tick()
    assert len(coach.sent) == 1


@pytest.mark.parametrize("bad", [[], ["8:00"], ["25:00"], ["12:30\n"], ["now"]])
def test_only_real_times(coach, bad):
    with pytest.raises(AnkiError):
        coach.change(times=bad)
    assert coach.view()["times"] == ["12:30", "19:30"]


@pytest.mark.parametrize("today,days", [("2026-01-05", 2), ("2026-01-04", 2), ("2026-01-06", 0)])
def test_streak(today, days):
    assert C.streak(FakeAnki.days, dt.date.fromisoformat(today)) == days


def test_a_failure_does_not_show_the_webhook_or_repeat(coach, monkeypatch):
    calls = []

    def post(url, **k):
        calls.append(url)
        raise C.httpx.ConnectError(f"cannot reach {url}")
    monkeypatch.setattr(C.httpx, "post", post)
    coach.send = coach.real_send
    coach.at("05 12:30")
    with pytest.raises(AnkiError) as e:
        coach.tick()
    assert "hidden" not in str(e.value) and e.value.__cause__ is None
    coach.tick()
    assert len(calls) == 1                      # not every few seconds
    coach.retry = 0
    with pytest.raises(AnkiError):
        coach.tick()
    assert len(calls) == 2                      # but again a minute later
    coach.at("05 13:01")
    coach.retry = 0
    coach.tick()
    assert len(calls) == 2                      # and not when it is too late


def test_without_settings_nothing_is_sent_and_it_says_why(coach):
    coach.hook = ""
    coach.at("05 12:30")
    coach.tick()
    assert not coach.sent and "integration" in coach.view()["problem"]


@pytest.mark.parametrize("url,zone", [("file:///etc/passwd", "Europe/Paris"), ("http://ha/x", "Nowhere"),
                                      (5, "Europe/Paris"),
                                      ("http://ha/x", "../../etc/passwd")])
def test_home_assistant_gives_a_real_address(coach, url, zone):
    with pytest.raises(AnkiError):
        coach.connect(url, zone)
    assert coach.hook == "http://ha/api/webhook/hidden"


def test_the_address_is_kept_privately_over_a_restart(coach):
    coach.connect("http://ha/new", "Asia/Shanghai")
    again = C.Coach(FakeAnki(), threading.Lock(), coach.path.parent)
    assert (again.hook, str(again.zone)) == ("http://ha/new", "Asia/Shanghai")
    assert coach.path.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize("answer", ["", "[]", "{}", '{"phones": null}'])
def test_a_200_from_nobody_is_not_a_delivery(coach, monkeypatch, answer):
    ok = C.httpx.Response(200, text=answer, request=C.httpx.Request("POST", "http://ha"))
    monkeypatch.setattr(C.httpx, "post", lambda *a, **k: ok)
    with pytest.raises(AnkiError):
        coach.real_send({})


def test_later_comes_once_and_not_when_off_or_after_midnight(coach):
    coach.at("05 13:20")
    coach.keep(sent="2026-01-05 12:30")
    coach.nudge_later(60)
    for t in ("05 14:19", "05 14:20", "05 14:21"):
        coach.at(t)
        coach.tick()
    assert len(coach.sent) == 1
    coach.nudge_later(60)
    coach.change(on=False)
    coach.change(on=True)
    coach.at("05 15:21")
    coach.tick()
    assert len(coach.sent) == 1
    coach.at("05 23:30")
    assert coach.nudge_later(60)["later"] is None


def test_settings_saved_at_the_same_time_are_all_kept(coach):
    def many(key):
        for n in range(200):
            coach.keep(**{key: n})
            seen.append(coach.state()[key] == n)
    seen = []
    both = [threading.Thread(target=many, args=(k,)) for k in ("a", "b")]
    [t.start() for t in both]
    [t.join() for t in both]
    assert len(seen) == 400 and all(seen)
