"""HSK 1 to 3 word lists, and which cards of the deck are which word."""
import html
import json
import pathlib
import re
import unicodedata
from collections import Counter, defaultdict

VERSIONS = {"old": "HSK 2.0", "new": "HSK 3.0 (2021)", "newest": "HSK 3.0 (2025 syllabus)"}
LEVELS = (1, 2, 3)
DATA = pathlib.Path(__file__).parent / "data"
HAN = re.compile(r"[㐀-鿿〇]")


def load():
    """version -> word -> entry"""
    out = {}
    for v in VERSIONS:
        words = {}
        for level in LEVELS:
            for e in json.loads((DATA / f"{v}-{level}.json").read_text("utf-8")):
                words.setdefault(e["s"], {
                    "word": e["s"], "level": level, "rank": e.get("q") or 10 ** 6,
                    "traditional": list(dict.fromkeys(f["t"] for f in e["f"])),
                    "pinyin": list(dict.fromkeys(f["i"]["y"] for f in e["f"])),
                    "meanings": [m for f in e["f"] for m in f["m"]][:4]})
        out[v] = words
    return out


LISTS = load()
# Any spelling -> the word as the lists have it.
SPELLINGS = {}
for _words in LISTS.values():
    for _w, _e in _words.items():
        SPELLINGS[_w] = _w
        for _t in _e["traditional"]:
            SPELLINGS.setdefault(_t, _w)


def clean(value):
    value = re.sub(r"\[sound:[^\]]*\]|<(style|script).*?</\1>", " ", value, flags=re.S | re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


def as_word(value):
    """The Chinese word a field holds, or "" when it holds anything else."""
    text = re.sub(r"[(\[（【].*?[)\]）】]", "", clean(value))
    text = re.sub(r"[\s·,，.。!！?？~～…-]", "", text)
    return SPELLINGS.get(text, text) if text and len(text) <= 8 and all(map(HAN.match, text)) else ""


def word_fields(notes):
    """note type -> the field that holds the word: the one that most often is a listed
    word, then the one that most often is Chinese at all."""
    score = defaultdict(Counter)
    for n in notes:
        for name, f in n["fields"].items():
            if w := as_word(f["value"]):
                score[n["modelName"]][name] += 100 if w in SPELLINGS else 1
    return {m: c.most_common(1)[0][0] for m, c in score.items()}


def plain_pinyin(text):
    """For comparing: no spaces, case, apostrophes; tones kept as marks."""
    text = unicodedata.normalize("NFC", clean(text).lower().replace("u:", "ü").replace("v", "ü"))
    return re.sub(r"[\s'’·-]", "", text)


def pinyin_field(note, word_field):
    names = [n for n in note["fields"] if n != word_field]
    return next((n for n in names if re.search(r"pinyin|拼音|reading|pronun", n, re.I)), None)


def pick_version(words):
    """The list that fits the deck best: covers it, and is covered by it."""
    def fit(v):
        both = len(words & LISTS[v].keys())
        return 2 * both / (len(words) + len(LISTS[v]))
    return max(VERSIONS, key=fit)
