"""The add-on's screen gate and start-up, without a container."""
import importlib.util
import json
import pathlib
import sys

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "server"))
import screen  # noqa: E402

spec = importlib.util.spec_from_file_location("start", ROOT / "addon/start.py")
start = importlib.util.module_from_spec(spec)
spec.loader.exec_module(start)


@pytest.mark.parametrize("peer,status", [("172.30.32.2", 200), ("172.30.32.1", 403), ("172.30.33.5", 403),
                                         ("127.0.0.1", 403)])
def test_only_home_assistant_sees_the_screen(tmp_path, peer, status):
    (tmp_path / "vnc.html").write_text("x")
    client = TestClient(screen.app(tmp_path), client=(peer, 1))
    for path in ("/", "/vnc.html"):
        # Saying one is somebody else does not help.
        assert client.get(path, headers={"X-Forwarded-For": screen.INGRESS}).status_code == status
    if status == 403:
        with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect("/websockify"):
            pass
        assert e.value.code == 1008


def test_the_secrets_are_kept_and_private(tmp_path, monkeypatch):
    monkeypatch.setattr(start, "SECRETS", tmp_path / "secrets.json")
    made = start.keys()
    assert start.keys() == made and len(made["mcp"]) > 30
    assert start.SECRETS.stat().st_mode & 0o077 == 0


def test_an_own_token_must_be_long():
    assert start.token({"mcp_token": ""}, {"mcp": "made"}) == "made"
    assert start.token({"mcp_token": "x" * 20}, {"mcp": "made"}) == "x" * 20
    for bad in ("short", "é" * 20, "x" * 20 + " ", "x" * 20 + "\n"):
        with pytest.raises(SystemExit) as e:
            start.token({"mcp_token": bad}, {"mcp": "made"})
        assert bad not in str(e.value)


def test_each_program_gets_only_its_own_secrets(monkeypatch):
    for k in ("DISPLAY", "QTWEBENGINE_DISABLE_SANDBOX", "QTWEBENGINE_CHROMIUM_FLAGS"):
        monkeypatch.setenv(k, "1")
    monkeypatch.setenv("SUPERVISOR_TOKEN", "supersecret")
    c = start.commands({"hsk_list": "auto"}, {"mcp": "mcpsecret", "anki": "ankisecret"})
    secrets = ("supersecret", "mcpsecret", "ankisecret")
    has = {name: [s for s in secrets if s in json.dumps(env)] for name, (_, _, env) in c.items()}
    assert has == {"anki": ["ankisecret"], "server": ["mcpsecret", "ankisecret"], "screen": []}
    assert c["server"][2]["HSK_VERSION"] == "" and {u for _, u, _ in c.values()} == {"anki", "app"}


def test_the_versions_agree():
    addon = (ROOT / "addon/config.yaml").read_text()
    version = json.loads((ROOT / "custom_components/anki_coach/manifest.json").read_text())["version"]
    assert f'version: "{version}"' in addon and f"## {version}" in (ROOT / "addon/CHANGELOG.md").read_text()


def test_the_screen_finds_its_socket_behind_ingress():
    from urllib.parse import parse_qs, urljoin, urlsplit
    page = urljoin("http://ha/api/hassio_ingress/tok/", screen.PAGE.split('replace("')[1].split('"')[0])
    # As noVNC does it: relative to its own page.
    assert urljoin(page, parse_qs(urlsplit(page).query)["path"][0]) == "http://ha/api/hassio_ingress/tok/websockify"
