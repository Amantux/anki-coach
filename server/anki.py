"""The only way to Anki. It can read and sync; nothing here can change a card."""
import os
import time

import httpx

READS = frozenset({"version", "sync", "deckNamesAndIds", "getDeckStats", "findCards", "findNotes",
                   "cardsInfo", "notesInfo", "getReviewsOfCards", "getNumCardsReviewedToday",
                   "getNumCardsReviewedByDay"})
SYNC_EVERY = 300


class AnkiError(Exception):
    """The message is for the person."""


class Anki:
    def __init__(self, url=None, key=None):
        self.url = url or os.environ.get("ANKI_URL", "http://127.0.0.1:8765")
        self.key = key or os.environ.get("ANKICONNECT_KEY", "")
        self.synced, self.sync_note = 0.0, ""

    def call(self, action, **params):
        if action not in READS:
            raise AnkiError(f"This server only reads the deck, so it does not do “{action}”.")
        try:
            r = httpx.post(self.url, json={"action": action, "version": 6, "key": self.key,
                                           "params": params}, timeout=120)
            answer = r.json()
        except (httpx.HTTPError, ValueError):
            raise AnkiError("Anki does not answer. It may still be starting, or a window in it "
                            "waits for you: open its screen to look.") from None
        if "auth not configured" in str(answer.get("error")):
            raise AnkiError("Anki on the server is not signed in to AnkiWeb yet (see the README).")
        if answer.get("error"):
            raise AnkiError(f"Anki could not do “{action}”: {str(answer['error'])[:200]}")
        return answer["result"]

    def many(self, action, field, ids, size=500):
        out = []
        for i in range(0, len(ids), size):
            out += self.call(action, **{field: ids[i:i + size]})
        return out

    def refresh(self, force=False):
        """Fetch what other devices did. A failure is told, and the saved deck is used."""
        if force or time.time() - self.synced > SYNC_EVERY:
            try:
                self.call("sync")
                self.sync_note = ""
            except AnkiError as exc:
                self.sync_note = f"Not synced, so this may be out of date. {exc}"
            self.synced = time.time()
        return self.sync_note or f"Synced {int(time.time() - self.synced)} seconds ago."
