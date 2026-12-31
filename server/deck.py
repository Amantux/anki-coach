"""What the deck says about your HSK words. Reads only."""
import os
import time
from collections import Counter, defaultdict

import hsk

from anki import AnkiError

MATURE_DAYS = 21
ORDER = ("mature", "young", "learning", "new", "suspended")


def card_state(c):
    if c["queue"] == -1:
        return "suspended"
    if c["type"] == 0:
        return "new"
    if c["type"] in (1, 3):
        return "learning"
    return "mature" if c["interval"] >= MATURE_DAYS else "young"


class Deck:
    """The words of one deck (or all), read once per question."""

    def __init__(self, anki, deck=""):
        if '"' in deck or "\\" in deck:
            raise AnkiError("A deck name cannot contain quotation marks or backslashes here.")
        query = f'deck:"{deck}"' if deck else "deck:*"
        cards = anki.many("cardsInfo", "cards", anki.call("findCards", query=query))
        self.cards = [c for c in cards if c]
        if deck and not self.cards:
            raise AnkiError(f"There are no cards in a deck called “{deck}”. deck_overview lists the decks.")
        ids = list(dict.fromkeys(c["note"] for c in self.cards))
        self.notes = {n["noteId"]: n for n in anki.many("notesInfo", "notes", ids) if n}
        self.field = hsk.word_fields(self.notes.values())
        self.word_of, self.notes_of, self.cards_of = {}, defaultdict(list), defaultdict(list)
        for i, n in self.notes.items():
            f = self.field.get(n["modelName"])
            if f and (w := hsk.as_word(n["fields"][f]["value"])):
                self.word_of[i] = w
                self.notes_of[w].append(i)
        for c in self.cards:
            if w := self.word_of.get(c["note"]):
                self.cards_of[w].append(c)

    def version(self, asked=""):
        asked = asked or os.environ.get("HSK_VERSION", "")
        if asked and asked not in hsk.VERSIONS:
            raise AnkiError(f"The HSK version is one of: {', '.join(hsk.VERSIONS)}.")
        return asked or hsk.pick_version(set(self.cards_of))

    def state(self, word):
        """How well a word is known: its weakest card in use counts, as each card of a
        word tests something else. "missing" without a card."""
        states = [card_state(c) for c in self.cards_of.get(word, [])]
        used = [s for s in states if s != "suspended"]
        return max(used or states, key=ORDER.index) if states else "missing"

    def entry(self, word, version):
        e = hsk.LISTS[version].get(word)
        if e:
            return {k: e[k] for k in ("word", "level", "pinyin", "meanings")}
        n = self.notes[self.notes_of[word][0]]
        return {"word": word, "level": None,
                "card": {k: hsk.clean(f["value"])[:120] for k, f in list(n["fields"].items())[:5]}}


def overview(anki):
    ids = anki.call("deckNamesAndIds")
    stats = anki.call("getDeckStats", decks=list(ids)) if ids else {}
    by_id = {s["deck_id"]: s for s in stats.values()}
    d = Deck(anki)
    kinds = Counter(n["modelName"] for n in d.notes.values())
    return {
        "decks": [{"name": name, "cards": by_id.get(i, {}).get("total_in_deck", 0),
                   "due_today": by_id.get(i, {}).get("review_count", 0) + by_id.get(i, {}).get("learn_count", 0),
                   "new_today": by_id.get(i, {}).get("new_count", 0)} for name, i in ids.items()],
        "note_types": [{"name": m, "notes": k, "word_field": d.field.get(m)} for m, k in kinds.most_common()],
        "chinese_words": len(d.cards_of),
        "closest_hsk_list": hsk.VERSIONS[d.version()]}


def progress(anki, deck="", version=""):
    d = Deck(anki, deck)
    v = d.version(version)
    levels = []
    for level in hsk.LEVELS:
        words = [w for w, e in hsk.LISTS[v].items() if e["level"] == level]
        count = Counter(d.state(w) for w in words)
        levels.append({"level": level, "words": len(words), "in_deck": len(words) - count["missing"],
                       **{s: count[s] for s in (*ORDER, "missing")}})
    return {"hsk_list": hsk.VERSIONS[v], "version": v, "levels": levels,
            "words_outside_hsk_1_to_3": len(d.cards_of.keys() - hsk.LISTS[v].keys()),
            "meaning": f"mature: comes back after {MATURE_DAYS} days or more; young: sooner. A word "
                       "counts as its weakest card."}


def missing(d, version, level=0, limit=20):
    """Next words to add: lowest level first, then the most common."""
    words = [e for w, e in hsk.LISTS[version].items() if w not in d.cards_of and level in (0, e["level"])]
    words.sort(key=lambda e: (e["level"], e["rank"], e["word"]))
    return len(words), [d.entry(e["word"], version) if e["word"] in d.cards_of else
                        {k: e[k] for k in ("word", "level", "pinyin", "meanings")} for e in words[:limit]]


def missing_words(anki, level=0, limit=20, deck="", version=""):
    d = Deck(anki, deck)
    v = d.version(version)
    total, words = missing(d, v, level, limit)
    return {"hsk_list": hsk.VERSIONS[v], "missing": total, "next": words}


def weak(anki, d, version, days=60, limit=20):
    """Words pressed "Again" most, lately first. Only on cards that were already learned:
    "Again" while first learning a word is normal."""
    seen = [c for w in d.cards_of for c in d.cards_of[w] if c["type"] != 0 and c["queue"] != -1]
    since = (time.time() - days * 86400) * 1000
    fails, tries = Counter(), Counter()
    ids = [c["cardId"] for c in seen]
    for i in range(0, len(ids), 500):
        for card, reviews in anki.call("getReviewsOfCards", cards=ids[i:i + 500]).items():
            for r in reviews:
                if r["id"] >= since and r["type"] == 1:
                    tries[int(card)] += 1
                    fails[int(card)] += r["ease"] == 1
    rows = []
    for w, cards in d.cards_of.items():
        ids = [c["cardId"] for c in cards]
        recent, lapses = sum(fails[i] for i in ids), sum(c["lapses"] for c in cards)
        if recent or lapses:
            rows.append({**d.entry(w, version), "forgot_lately": recent,
                         "reviews_lately": sum(tries[i] for i in ids), "forgot_ever": lapses,
                         "state": d.state(w)})
    rows.sort(key=lambda r: (-r["forgot_lately"], -r["forgot_ever"], r["word"]))
    return rows[:limit]


def weak_words(anki, days=60, limit=20, deck="", version=""):
    d = Deck(anki, deck)
    return {"days": days, "words": weak(anki, d, d.version(version), days, limit)}


def check_cards(anki, deck="", limit=50):
    d = Deck(anki, deck)
    doubles, no_pinyin, other_pinyin = [], [], []
    known = {}
    for words in hsk.LISTS.values():
        for w, e in words.items():
            known.setdefault(w, set()).update(map(hsk.plain_pinyin, e["pinyin"]))
    for w, ids in d.notes_of.items():
        if len(ids) > 1:
            doubles.append({"word": w, "notes": ids})
        for i in ids:
            n = d.notes[i]
            f = hsk.pinyin_field(n, d.field[n["modelName"]])
            if not f:
                continue
            value = hsk.clean(n["fields"][f]["value"])
            if not value:
                no_pinyin.append({"word": w, "note": i})
            elif (w in known and any(has_tone(ch) for ch in value)
                  and hsk.plain_pinyin(value) not in known[w]):
                other_pinyin.append({"word": w, "note": i, "card_says": value[:60],
                                     "dictionary_says": dictionary_pinyin(w)})
    unread = [i for i in d.notes if i not in d.word_of]
    return {"duplicates": {"count": len(doubles), "first": doubles[:limit]},
            "pinyin_empty": {"count": len(no_pinyin), "first": no_pinyin[:limit]},
            "pinyin_differs": {"count": len(other_pinyin), "first": other_pinyin[:limit],
                               "note": "Not always wrong: tone changes and several readings are normal."},
            "notes_without_a_chinese_word": {"count": len(unread), "first": unread[:10]}}


def has_tone(ch):
    return ch.lower() in "āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ"


def dictionary_pinyin(word):
    return next(e["pinyin"] for words in hsk.LISTS.values() if (e := words.get(word)))


def lesson(anki, new_words=5, deck="", version=""):
    d = Deck(anki, deck)
    v = d.version(version)
    due_ids = set(anki.call("findCards", query=(f'deck:"{deck}" ' if deck else "") + "is:due -is:suspended"))
    due = [w for w, cards in d.cards_of.items() if any(c["cardId"] in due_ids for c in cards)]
    unseen = [w for w in d.cards_of if d.state(w) == "new"]
    unseen.sort(key=lambda w: min(c["due"] for c in d.cards_of[w]))
    fresh = [d.entry(w, v) for w in unseen[:new_words]]
    if len(fresh) < new_words:
        fresh += missing(d, v, limit=new_words - len(fresh))[1]
    return {"hsk_list": hsk.VERSIONS[v],
            "due_today": {"count": len(due), "words": [d.entry(w, v) for w in due[:30]]},
            "weak": weak(anki, d, v, limit=10), "new_words": fresh,
            "known_words": sorted(w for w in d.cards_of if d.state(w) in ("mature", "young"))}


def find(anki, text, limit=20):
    want = {text, hsk.SPELLINGS.get(text, text)}
    d = Deck(anki)
    low = text.lower()
    hits = [i for i, n in d.notes.items() if d.word_of.get(i) in want
            or any(low in hsk.clean(f["value"]).lower() for f in n["fields"].values())]
    hits.sort(key=lambda i: d.word_of.get(i) not in want)
    cards = defaultdict(list)
    for c in d.cards:
        cards[c["note"]].append(c)
    return {"found": len(hits), "notes": [{
        "note": i, "deck": cards[i][0]["deckName"], "tags": d.notes[i]["tags"],
        "fields": {k: hsk.clean(f["value"])[:300] for k, f in d.notes[i]["fields"].items()},
        "cards": [{"state": card_state(c), "interval_days": max(c["interval"], 0), "reviews": c["reps"],
                   "forgotten": c["lapses"]} for c in cards[i]]} for i in hits[:limit]]}
