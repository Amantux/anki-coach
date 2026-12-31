"""The study coach: what today looks like, and nudges to Home Assistant at the right moment.

Home Assistant is only told things (over a webhook), so it needs no access to this server.
A nudge is skipped when nothing is waiting, and taken back once the cards are done.
"""
import datetime as dt
import json
import os
import pathlib
import re
import threading
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import deck as D
import httpx

from anki import AnkiError

START = {"on": True, "times": ["12:30", "19:30"], "quiet_until": "", "sent": "", "waiting": ""}
SECONDS_A_CARD = 8
LOOK_AGAIN = 600        # after a nudge: how often to see whether the cards are done
LATE = 1800             # a nudge missed by more (the server was off) is dropped


class Coach:
    def __init__(self, anki, lock, path=None, now=None):
        self.anki, self.lock = anki, lock
        self.path = pathlib.Path(path or os.environ.get("STATE_DIR", "/state")) / "coach.json"
        self.hook = os.environ.get("HA_WEBHOOK_URL", "")
        name = os.environ.get("TZ", "")
        try:
            self.zone = ZoneInfo(name) if name else None
        except (ZoneInfoNotFoundError, ValueError):
            raise SystemExit(f"TZ is not a time zone: {name!r}. Example: Europe/Paris") from None
        self.now = now or (lambda: dt.datetime.now(self.zone))
        self.looked = 0.0

    # --- settings ---
    def state(self):
        try:
            return {**START, **json.loads(self.path.read_text())}
        except (FileNotFoundError, ValueError):
            return dict(START)

    def keep(self, **changes):
        state = {**self.state(), **changes}
        part = self.path.with_suffix(".part")
        part.write_text(json.dumps(state))
        part.replace(self.path)
        return state

    def problem(self):
        if not self.zone:
            return "Nudges are off: TZ (your time zone) is not set in .env."
        if not self.hook:
            return "Nudges are off: HA_WEBHOOK_URL is not set in .env."
        return ""

    def view(self):
        s = self.state()
        return {"on": s["on"], "times": s["times"], "quiet_until": s["quiet_until"] or None,
                "time_zone": str(self.zone) if self.zone else None, "problem": self.problem() or None}

    def change(self, times=None, on=None, quiet_days=None):
        new = {}
        if times is not None:
            if not 1 <= len(times) <= 6 or not all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) for t in times):
                raise AnkiError("Times are 1 to 6 of the form 07:30 or 19:30.")
            new["times"] = sorted(set(times))
        if on is not None:
            new["on"] = on
        if quiet_days is not None:
            if not 0 <= quiet_days <= 60:
                raise AnkiError("Quiet days are 0 (nudge again) to 60.")
            new["quiet_until"] = str(self.now().date() + dt.timedelta(quiet_days)) if quiet_days else ""
        self.keep(**new)
        return self.view()

    # --- today ---
    def today(self):
        a = self.anki
        due = len(a.call("findCards", query="is:due -is:suspended -is:buried"))
        names = a.call("deckNamesAndIds")
        # A parent deck counts its children, so only the top ones.
        tops = {names[n] for n in names if "::" not in n}
        new = sum(s["new_count"] for s in a.call("getDeckStats", decks=list(names)).values()
                  if s["deck_id"] in tops)
        done = a.call("getNumCardsReviewedToday")
        return {"due": due, "new": new, "done_today": done, "minutes_left": -(-(due + new) * SECONDS_A_CARD // 60),
                "streak_days": streak(a.call("getNumCardsReviewedByDay"),
                                      (self.now() - dt.timedelta(hours=4)).date())}     # Anki's day starts at 4

    def message(self, last):
        """What to say now, or None when there is nothing to do."""
        t = self.today()
        if not t["due"] and (t["done_today"] or not t["new"]):
            return None
        weak = D.weak_words(self.anki, days=30, limit=10)["words"]
        word = weak[self.now().toordinal() % len(weak)] if weak else None
        parts = [f"{t['due']} card{'s' * (t['due'] != 1)} to review"] if t["due"] else []
        what = " and ".join(parts + ([f"{t['new']} new"] if t["new"] else []))
        if last and t["streak_days"] > 1 and not t["done_today"]:
            title = f"Keep your {t['streak_days']}-day streak"
        elif t["done_today"]:
            title = "Good start, a few left"
        else:
            title = "Time for Chinese 加油"
        text = f"{what}, about {max(1, t['minutes_left'])} min."
        out = {"kind": "nudge", "title": title, "message": text, "word": "", "answer": ""}
        if word:
            pinyin, meaning = said(word)
            out.update(message=f"{text} Do you still know {word['word']}?", word=word["word"],
                       answer=": ".join(filter(None, (pinyin, meaning))))
        return out

    # --- sending ---
    def send(self, body):
        try:
            r = httpx.post(self.hook, json=body, timeout=15)
            r.raise_for_status()
        except (httpx.HTTPError, httpx.InvalidURL):
            # Never the error's own text: it holds the address, which is the secret.
            raise AnkiError("Home Assistant did not take the message. Check HA_WEBHOOK_URL.") from None

    def nudge_now(self):
        if p := self.problem():
            raise AnkiError(p)
        self.anki.refresh(force=True)
        body = self.message(last=False)
        if not body:
            return {"sent": False, "why": "Nothing is waiting: all done for today."}
        self.send(body)
        self.keep(waiting=str(self.now().date()))
        return {"sent": True, **body}

    def tick(self):
        """Called often. Sends a nudge whose time has come, or takes one back."""
        if self.problem():
            return
        now, s = self.now(), self.state()
        day = str(now.date())
        come = [t for t in s["times"] if t <= now.strftime("%H:%M") and f"{day} {t}" > s["sent"]]
        if come:
            t = come[-1]
            late = (now - now.replace(hour=int(t[:2]), minute=int(t[3:]), second=0)).total_seconds()
            # Kept first: a failure must not turn into a nudge every few seconds.
            self.keep(sent=f"{day} {t}")
            if s["on"] and day >= s["quiet_until"] and late <= LATE:
                with self.lock:
                    self.anki.refresh(force=True)
                    body = self.message(last=t == s["times"][-1])
                if body:
                    self.send(body)
                    self.keep(waiting=day)
                    self.looked = time.monotonic()
        elif s["waiting"] and time.monotonic() - self.looked > LOOK_AGAIN:
            self.looked = time.monotonic()
            if s["waiting"] != day:
                return self.keep(waiting="")
            with self.lock:
                self.anki.refresh(force=True)
                left = self.today()
            if not left["due"] and left["done_today"]:
                self.send({"kind": "done", "title": "", "message": "", "word": "", "answer": ""})
                self.keep(waiting="")

    def run(self, every=20):
        while True:
            try:
                self.tick()
            except AnkiError as exc:
                print("coach:", exc, flush=True)
            except Exception as exc:  # noqa: BLE001 - the coach must not stop for good
                print("coach: failed,", type(exc).__name__, flush=True)
            time.sleep(every)

    def start(self):
        print("coach:", self.problem() or f"nudges at {', '.join(self.state()['times'])} {self.zone}", flush=True)
        threading.Thread(target=self.run, daemon=True).start()


def streak(by_day, today):
    """Days in a row with a review, up to today, or yesterday while today has none yet."""
    days = {dt.date.fromisoformat(d) for d, n in by_day if n}
    day, n = today if today in days else today - dt.timedelta(1), 0
    while day in days:
        n, day = n + 1, day - dt.timedelta(1)
    return n


def said(word):
    if word.get("pinyin"):
        return " / ".join(word["pinyin"][:2]), "; ".join(word["meanings"][:2])
    return "", ", ".join(v for v in word.get("card", {}).values() if v and v != word["word"])[:200]
