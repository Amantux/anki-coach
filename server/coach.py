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

START = {"on": True, "times": ["12:30", "19:30"], "quiet_until": "", "sent": "", "waiting": "",
         "later": "", "hook": "", "zone": ""}     # the last two come from the Home Assistant integration
SECONDS_A_CARD = 8
LOOK_AGAIN = 600        # after a nudge: how often to see whether the cards are done
LATE = 1800             # a nudge missed by more (the server was off) is dropped
RETRY = 60              # until then: how often a failed one is tried again
MINUTE = "%Y-%m-%d %H:%M"


class Coach:
    def __init__(self, anki, lock, path=None, now=None):
        self.anki, self.lock = anki, lock
        self.saving = threading.Lock()      # its own: nudge_now holds the other one when it saves
        self.path = pathlib.Path(path or os.environ.get("STATE_DIR", "/state")) / "coach.json"
        s = self.state()
        self.hook = s["hook"]
        self.zone = None
        if name := s["zone"] or os.environ.get("TZ", ""):
            try:
                self.zone = ZoneInfo(name)
            except (ZoneInfoNotFoundError, ValueError):
                raise SystemExit(f"TZ is not a time zone: {name!r}. Example: Europe/Paris") from None
        self.now = now or (lambda: dt.datetime.now(self.zone))
        self.looked = self.retry = 0.0

    # --- settings ---
    def state(self):
        try:
            return {**START, **json.loads(self.path.read_text())}
        except (FileNotFoundError, ValueError):
            return dict(START)

    def keep(self, **changes):
        with self.saving:
            state = {**self.state(), **changes}
            part = self.path.with_suffix(".part")
            part.touch(mode=0o600)      # it holds the webhook address
            part.write_text(json.dumps(state))
            part.replace(self.path)
        return state

    def connect(self, webhook_url, time_zone):
        """Home Assistant says where nudges go. An empty address ends them."""
        try:
            zone = ZoneInfo(time_zone)
            good = not webhook_url or httpx.URL(webhook_url).scheme in ("http", "https")
        except (ZoneInfoNotFoundError, ValueError, TypeError, httpx.InvalidURL):
            good = False
        if not good:
            raise AnkiError("That is not a web address and a time zone.")
        self.keep(hook=webhook_url, zone=time_zone)
        self.hook, self.zone = webhook_url, zone
        return self.view()

    def problem(self):
        if not self.zone:
            return "Nudges are off: add the Anki study coach integration in Home Assistant."
        if not self.hook:
            return "Nudges are off: add the Anki study coach integration in Home Assistant."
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
        if on is False or quiet_days:
            new["later"] = ""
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
                                      (self.now() - dt.timedelta(hours=4)).date()),     # Anki's day starts at 4
                "word": self.word()}

    def word(self):
        """A weak word to think about, another one each day."""
        weak = D.weak_words(self.anki, days=30, limit=10)["words"]
        if not weak:
            return None
        w = weak[self.now().toordinal() % len(weak)]
        pinyin, meaning = said(w)
        return {"word": w["word"], "pinyin": pinyin, "meaning": meaning}

    def message(self, last):
        """What to say now, or None when there is nothing to do."""
        t = self.today()
        if not t["due"] and (t["done_today"] or not t["new"]):
            return None
        word = t["word"]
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
            out.update(message=f"{text} Do you still know {word['word']}?", word=word["word"],
                       answer=": ".join(filter(None, (word["pinyin"], word["meaning"]))))
        return out

    # --- sending ---
    def send(self, body):
        """The number of phones it goes to. Home Assistant also answers 200 when nobody listens."""
        try:
            answer = httpx.post(self.hook, json=body, timeout=15).raise_for_status().json()
            return int(answer["phones"])
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError):
            # Never the error's own text: it holds the address, which is the secret.
            raise AnkiError("Home Assistant did not take the nudge. Is it running, with the "
                            "Anki Study Coach loaded?") from None

    def nudge_now(self):
        if p := self.problem():
            raise AnkiError(p)
        self.anki.refresh(force=True)
        body = self.message(last=False)
        if not body:
            return {"sent": False, "why": "Nothing is waiting: all done for today."}
        phones = self.send(body)
        self.keep(waiting=str(self.now().date()), later="")
        out = {"sent": True, "phones": phones, **body}
        return out if phones else {**out, "note": "No phone is chosen in the Anki Study Coach options."}

    def nudge_later(self, minutes):
        if not 1 <= minutes <= 720:
            raise AnkiError("Minutes are 1 to 720.")
        now = self.now()
        at = now + dt.timedelta(minutes=minutes)
        if at.date() != now.date():
            self.keep(later="")
            return {"later": None, "why": "That is after midnight, so the next daily nudge comes instead."}
        return {"later": self.keep(later=at.strftime(MINUTE))["later"]}

    def tick(self):
        """Called often. Sends a nudge whose time has come, or takes one back."""
        if self.problem() or time.monotonic() < self.retry:
            return
        now, s = self.now(), self.state()
        day = str(now.date())
        times = [f"{day} {t}" for t in s["times"]]
        come = [t for t in times if t > s["sent"]] + ([s["later"]] if s["later"] else [])
        come = [t for t in come if t <= now.strftime(MINUTE)]
        if come:
            t = max(come)
            late = (now - dt.datetime.strptime(t, MINUTE).replace(tzinfo=now.tzinfo)).total_seconds()
            if s["on"] and day >= s["quiet_until"] and late <= LATE:
                try:
                    with self.lock:
                        self.anki.refresh(force=True)
                        body = self.message(last=t == times[-1])
                    if body:
                        self.send(body)
                        self.keep(waiting=day)
                        self.looked = time.monotonic()
                except AnkiError:
                    self.retry = time.monotonic() + RETRY
                    raise
            self.keep(sent=max(t, s["sent"]), later="")
        elif s["waiting"] and time.monotonic() - self.looked > LOOK_AGAIN:
            self.looked = time.monotonic()
            if s["waiting"] != day:
                self.keep(waiting="")
                return
            with self.lock:
                self.anki.refresh(force=True)
                left = self.today()
            if not left["due"] and left["done_today"]:
                self.send({"kind": "done", "title": "", "message": "", "word": "", "answer": ""})
                self.keep(waiting="", later="")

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
