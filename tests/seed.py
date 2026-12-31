"""Fill a TEST Anki with a made-up HSK deck, over AnkiConnect. Refuses a deck with cards."""
import json
import os
import sys
import time
import urllib.request

URL = os.environ.get("ANKI_URL", "http://127.0.0.1:8765")


def call(action, **params):
    body = json.dumps({"action": action, "version": 6, "key": os.environ["ANKICONNECT_KEY"], "params": params})
    answer = json.load(urllib.request.urlopen(URL, body.encode(), timeout=60))
    if answer["error"]:
        raise SystemExit(f"{action}: {answer['error']}")
    return answer["result"]


if call("findCards", query="deck:*"):
    sys.exit("this Anki has cards already: nothing changed")
call("createDeck", deck="HSK Test")
call("createModel", modelName="Chinese", inOrderFields=["Hanzi", "Pinyin", "English"],
     cardTemplates=[{"Name": "Read", "Front": "{{Hanzi}}", "Back": "{{Pinyin}} {{English}}"}])
WORDS = [("爱", "ài", "to love"), ("<b>你好</b>", "nǐ hǎo", "hello"), ("朋友", "péng you", "friend"),
         ("學生", "xué sheng", "student"), ("水", "shuí", "water, wrong tone"), ("安静", "", "quiet"),
         ("爱", "ài", "love, a second note"), ("电脑", "diàn nǎo", "computer"), ("葡萄牙", "Pú táo yá", "Portugal"),
         ("not Chinese", "", "a stray note")]
ids = [call("addNote", note={"deckName": "HSK Test", "modelName": "Chinese", "tags": ["test"],
                             "options": {"allowDuplicate": True},
                             "fields": dict(zip(("Hanzi", "Pinyin", "English"), w))}) for w in WORDS]
cards = {w[0]: call("findCards", query=f"nid:{i}")[0] for w, i in zip(WORDS, ids)}
now = int(time.time() * 1000)
day = 86_400_000
# [id, card, usn, ease, interval, last interval, factor, time, type]: 朋友 was forgotten twice lately.
call("insertReviews", reviews=[[now - k * day + k, cards["朋友"], -1, e, 3, 3, 2500, 4000, 1]
                               for k, e in ((9, 3), (6, 1), (3, 1), (1, 3))])
call("setDueDate", cards=[cards["朋友"]], days="0")
call("setDueDate", cards=[cards["电脑"]], days="40")
call("suspend", cards=[cards["葡萄牙"]])
print("seeded", len(ids))
