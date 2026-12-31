"""Runs the Home Assistant add-on: Anki, the MCP server and Anki's screen, and tells Home Assistant
where they are, so that the integrations set themselves up."""
import json
import os
import pathlib
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

DATA = pathlib.Path("/data")
SECRETS = DATA / "secrets.json"
PYTHON = "/opt/server/bin/python"
PORT = 8790


def options():
    try:
        return json.loads((DATA / "options.json").read_text())
    except FileNotFoundError:
        return {}


def keys():
    """Made once and kept, so a restart does not lock Home Assistant out."""
    try:
        return json.loads(SECRETS.read_text())
    except FileNotFoundError:
        made = {"mcp": secrets.token_urlsafe(32), "anki": secrets.token_urlsafe(32)}
        part = SECRETS.with_suffix(".part")
        part.touch(mode=0o600)
        part.write_text(json.dumps(made))
        part.replace(SECRETS)
        return made


def token(opts, made):
    own = opts.get("mcp_token") or ""
    if own and not re.fullmatch(r"[A-Za-z0-9._~-]{20,}", own):
        sys.exit("mcp_token must be 20 or more letters, digits or . _ ~ - characters. Or leave it empty.")
    return own or made["mcp"]


def folder(name, user):
    path = DATA / name
    path.mkdir(exist_ok=True)
    for p in (path, *path.rglob("*")):       # a restored backup can have another owner
        if not p.is_symlink():
            shutil.chown(p, user, user)


def commands(opts, made):
    """What runs, as whom, and with which settings: each gets only its own secrets."""
    base = {k: os.environ[k] for k in ("PATH", "LANG", "TZ") if k in os.environ}
    look = {k: os.environ[k] for k in ("DISPLAY", "QTWEBENGINE_DISABLE_SANDBOX", "QTWEBENGINE_CHROMIUM_FLAGS")}
    return {
        "anki": (["bash", "/entrypoint.sh"], "anki", {
            **base, **look, "HOME": "/home/anki", "ANKI_BASE": "/data/anki", "ANKI_BIND": "127.0.0.1",
            "ANKICONNECT_KEY": made["anki"]}),
        "server": ([PYTHON, "/app/server.py"], "app", {
            **base, "MCP_TOKEN": token(opts, made), "ANKICONNECT_KEY": made["anki"], "STATE_DIR": "/data/state",
            "ANKI_URL": "http://127.0.0.1:8765",
            "HSK_VERSION": "" if opts.get("hsk_list", "auto") == "auto" else opts["hsk_list"]}),
        "screen": ([PYTHON, "/app/screen.py"], "app", base),
    }


def run(command, user, env):
    return subprocess.Popen(command, user=user, group=user, extra_groups=[], env=env, cwd="/")


def supervisor(path, body=None):
    request = urllib.request.Request(
        f"http://supervisor{path}", json.dumps(body).encode() if body else None,
        {"Authorization": f"Bearer {os.environ['SUPERVISOR_TOKEN']}", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as r:
        return json.load(r).get("data")


def answers(secret):
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/tool/nudge_settings", b"{}",
                                     {"Authorization": f"Bearer {secret}"})
    try:
        with urllib.request.urlopen(request, timeout=5) as r:
            return r.status == 200
    except OSError:
        return False


def announce(secret):
    """Home Assistant then offers the integration (service anki_coach), and its own MCP
    integration for Assist (service mcp)."""
    while not answers(secret):
        time.sleep(1)
    for wait in (5, 15, 30, 60, 120, 300, 600):
        try:
            host = supervisor("/addons/self/info")["hostname"]      # the name Home Assistant can reach
            supervisor("/discovery", {"service": "anki_coach", "config": {"host": host, "port": PORT, "token": secret}})
            supervisor("/discovery", {"service": "mcp", "config": {"url": f"http://{host}:{PORT}/mcp",
                                                                   "token": secret}})
            return print("start: told Home Assistant where to find this", flush=True)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"start: could not reach the Supervisor ({type(exc).__name__}), again in {wait} s", flush=True)
            time.sleep(wait)
    print("start: Home Assistant was not told. Restart the add-on to try again.", flush=True)


def main():
    opts, made = options(), keys()
    folder("anki", "anki")
    folder("state", "app")
    todo = commands(opts, made)
    running = {name: run(*what) for name, what in todo.items()}
    stop = threading.Event()
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: stop.set())
    if "SUPERVISOR_TOKEN" in os.environ:
        threading.Thread(target=announce, args=(token(opts, made),), daemon=True).start()
    code = 0
    while not stop.wait(1):
        for name, process in running.items():
            if process.poll() is None:
                continue
            print(f"start: {name} stopped ({process.returncode})", flush=True)
            if name != "anki":
                code = 1
                stop.set()
            elif not stop.wait(5):      # someone closed its window
                running[name] = run(*todo[name])
    for process in running.values():
        process.terminate()
    end = time.monotonic() + 20         # Anki saves and closes the deck
    for process in running.values():
        try:
            process.wait(max(0.1, end - time.monotonic()))
        except subprocess.TimeoutExpired:
            process.kill()
    sys.exit(code)


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        sys.exit(not answers(token(options(), keys())))
    main()
