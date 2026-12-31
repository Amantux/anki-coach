"""The rules, without Anki. tests/seed.py and tests/try_mcp.py test the real thing."""
import asyncio
import pathlib
import sys
import time

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "server"))
import deck as D  # noqa: E402
import hsk  # noqa: E402

import server  # noqa: E402
from anki import Anki, AnkiError  # noqa: E402


def card(i, note, type=0, interval=0, queue=None, lapses=0):
    return {"cardId": i, "note": note, "type": type, "queue": type if queue is None else queue,
            "interval": interval, "lapses": lapses, "reps": 1, "due": i, "deckName": "HSK"}


class FakeAnki(Anki):
    def __init__(self, notes, cards, reviews=()):
        self.data = {"cardsInfo": {c["cardId"]: c for c in cards}, "notesInfo": {
            i: {"noteId": i, "modelName": "M", "tags": [], "fields": {
                k: {"value": v} for k, v in zip(("English", "Hanzi", "Pinyin"), f)}} for i, f in notes.items()}}
        self.reviews = dict(reviews)

    def call(self, action, **p):
        if action == "findCards":
            return list(self.data["cardsInfo"])
        if action == "getReviewsOfCards":
            return {str(c): self.reviews.get(c, []) for c in p["cards"]}
        return [self.data[action][i] for i in p[{"cardsInfo": "cards", "notesInfo": "notes"}[action]]]


@pytest.fixture
def anki():
    notes = {1: ("love", "<b>爱</b>", "ài"), 2: ("student", "學生", "xuésheng"), 3: ("water", "水", "shuí"),
             4: ("friend", "朋友（péng you）", ""), 5: ("love again", "爱", "ài")}
    now = time.time() * 1000
    return FakeAnki(notes, [card(10, 1, 2, 30), card(11, 1, 2, 3), card(20, 2, 2, 30), card(30, 3),
                            card(40, 4, 2, 9, lapses=1), card(50, 5, 2, 50, queue=-1)],
                    {40: [{"id": now, "type": 1, "ease": 1}, {"id": now - 90 * 86_400_000, "type": 1, "ease": 1},
                          {"id": now, "type": 0, "ease": 1}]})


@pytest.mark.parametrize("action", ["addNote", "deleteNotes", "updateNoteFields", "answerCards", "multi",
                                    "setDueDate", "importPackage", "guiExitAnki"])
def test_nothing_but_reading_reaches_anki(action, monkeypatch):
    monkeypatch.setattr("httpx.post", lambda *a, **k: pytest.fail("it was sent"))
    with pytest.raises(AnkiError, match="only reads"):
        Anki("http://x", "k").call(action)


def test_words_are_found_whatever_the_field_order_script_or_markup(anki):
    d = D.Deck(anki)
    assert d.field == {"M": "Hanzi"}
    assert set(d.cards_of) == {"爱", "学生", "水", "朋友"}


def test_a_word_counts_as_its_weakest_card_in_use(anki):
    d = D.Deck(anki)
    assert [d.state(w) for w in ("爱", "学生", "水", "朋友", "猫")] == ["young", "mature", "new", "young", "missing"]


def test_weak_words_count_lately_and_not_first_learning(anki):
    (w,) = D.weak_words(anki)["words"]
    assert (w["word"], w["forgot_lately"], w["forgot_ever"]) == ("朋友", 1, 1)


def test_checks(anki):
    r = D.check_cards(anki)
    assert [x["word"] for x in r["duplicates"]["first"]] == ["爱"]
    assert [x["word"] for x in r["pinyin_empty"]["first"]] == ["朋友"]
    assert [x["word"] for x in r["pinyin_differs"]["first"]] == ["水"]


def test_missing_words_are_not_in_the_deck_and_in_order(anki):
    r = D.missing_words(anki, limit=600, version="old")
    words = [w["word"] for w in r["next"]]
    assert r["missing"] == len(words) and "学生" not in words and "猫" in words
    assert [w["level"] for w in r["next"]] == sorted(w["level"] for w in r["next"])


def test_the_webhook_address_is_not_logged():
    assert not server.logging.getLogger("httpx").isEnabledFor(server.logging.INFO)


@pytest.mark.parametrize("version", hsk.VERSIONS)
def test_the_list_is_found_from_the_deck(version):
    assert hsk.pick_version(set(hsk.LISTS[version])) == version


def test_a_deck_name_cannot_change_the_search(anki):
    with pytest.raises(AnkiError):
        D.Deck(anki, 'x" or deck:"y')


@pytest.mark.parametrize("path,header,status,inner", [
    ("/mcp", b"Bearer secret", 200, "/mcp"), ("/secret/mcp", b"", 200, "/mcp"), ("/mcp", b"", 401, None),
    ("/mcp", b"Bearer secre", 401, None), ("/wrong/mcp", b"", 401, None), ("/", b"", 401, None),
    ("/é/mcp", b"", 401, None)])
def test_the_token_guards_every_request(path, header, status, inner):
    seen, sent = [], []

    async def app(scope, receive, send):
        seen.append(scope["path"])
        await send({"type": "http.response.start", "status": 200})

    async def send(m):
        sent.append(m)
    scope = {"type": "http", "path": path, "headers": [(b"authorization", header)]}
    asyncio.run(server.Gate(app, "secret")(scope, None, send))
    assert sent[0]["status"] == status and seen == ([inner] if inner else [])


@pytest.mark.parametrize("token,path,body,status", [
    ("wrong", "tool/nudge_settings", {}, 401), ("wrong", "connect", {}, 401),
    ("secret", "tool/nudge_settings", {}, 200), ("secret", "tool/nope", {}, 400), ("secret", "tool/find_cards", {}, 400),
    ("secret", "tool/nudge_settings", [1], 400), ("secret", "connect", {"webhook_url": "http://ha"}, 400)])
def test_the_addresses_for_home_assistant(tmp_path, monkeypatch, token, path, body, status):
    from starlette.testclient import TestClient
    monkeypatch.setattr(server.coach, "path", tmp_path / "coach.json")
    client = TestClient(server.Gate(server.mcp.streamable_http_app(), "secret"))
    r = client.post(f"/api/{path}", json=body, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == status
    if status == 200:
        assert r.json()["times"] == ["12:30", "19:30"]
