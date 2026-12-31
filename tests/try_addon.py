"""Runs the add-on image as Home Assistant's Supervisor would, with a stand-in Supervisor.
Usage: python tests/try_addon.py <image>. Needs Docker. Add --keep to leave it running."""
import json
import subprocess
import sys
import time

IMAGE, KEEP = sys.argv[1], "--keep" in sys.argv
NET, ADDON, BOSS, DATA = "anki-try", "anki-try-addon", "anki-try-supervisor", "anki-try-data"
PYTHON = "/opt/server/bin/python"
SUPERVISOR = '''
import http.server, json
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.say({"hostname": "%s"})
    def do_POST(s):
        print(s.rfile.read(int(s.headers["Content-Length"])).decode(), flush=True); s.say({"uuid": "1"})
    def say(s, data):
        good = s.headers["Authorization"] == "Bearer boss-token"
        b = json.dumps({"result": "ok", "data": data}).encode()
        s.send_response(200 if good else 401); s.end_headers(); s.wfile.write(b)
    def log_message(s, *a): pass
http.server.HTTPServer(("0.0.0.0", 80), H).serve_forever()
''' % ADDON
# As Home Assistant's ingress, then as another add-on.
SCREEN = '''
import asyncio, urllib.request, urllib.error, websockets
async def main():
    try:
        page = urllib.request.urlopen("http://%s:8099/vnc.html").status
    except urllib.error.HTTPError as e:
        page = e.code
    try:
        async with websockets.connect("ws://%s:8099/websockify") as ws:
            print(page, (await ws.recv())[:3].decode())
    except websockets.exceptions.WebSocketException:
        print(page, "refused")
asyncio.run(main())
''' % (ADDON, ADDON)


def docker(*args, check=True, both=False):
    r = subprocess.run(["docker", *args], text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT if both else subprocess.PIPE)
    if check and r.returncode:
        raise SystemExit(f"docker {args[0]} failed: {r.stderr or r.stdout}")
    return r.stdout.strip()


def wait(what, ready, seconds=90):
    end = time.time() + seconds
    while time.time() < end:
        if value := ready():
            return value
        time.sleep(1)
    print(docker("logs", ADDON, check=False, both=True)[-3000:])
    raise SystemExit(f"FAILED: {what}")


def expect(what, good):
    print("ok  " if good else "FAIL", what, flush=True)
    if not good:
        print(docker("logs", ADDON, check=False, both=True)[-3000:])
        raise SystemExit(1)


def clean():
    docker("rm", "-f", ADDON, BOSS, check=False)
    docker("volume", "rm", DATA, check=False)
    docker("network", "rm", NET, check=False)


def told():
    lines = [json.loads(x) for x in docker("logs", BOSS).splitlines()]
    return {x["service"]: x["config"] for x in lines} if len(lines) >= 2 else None


def peer(ip):
    return docker("run", "--rm", "--network", NET, "--ip", ip, "--entrypoint", PYTHON, IMAGE, "-c", SCREEN)


clean()
docker("network", "create", "--subnet", "172.30.32.0/23", "--ip-range", "172.30.33.128/25", NET)
docker("run", "-d", "--name", BOSS, "--network", NET, "--network-alias", "supervisor", "--entrypoint", "python",
       IMAGE, "-u", "-c", SUPERVISOR)
docker("run", "-d", "--name", ADDON, "--network", NET, "-v", f"{DATA}:/data", "-e", "TZ=Europe/Paris",
       "-e", "SUPERVISOR_TOKEN=boss-token", IMAGE)
found = wait("Home Assistant is told", told)
token = found["anki_coach"]["token"]
expect("both integrations are told", found == {
    "anki_coach": {"host": ADDON, "port": 8790, "token": token},
    "mcp": {"url": f"http://{ADDON}:8790/mcp", "token": token}})

ASK = f'''import urllib.request
r = urllib.request.Request("http://{ADDON}:8790/api/tool/study_today", b"{{}}", {{"Authorization": "Bearer {token}"}})
print(urllib.request.urlopen(r, timeout=60).read().decode())'''


def deck():
    out = docker("exec", BOSS, "python", "-c", ASK, check=False)
    return json.loads(out) if '"due"' in out else None


expect("Anki answers through the server", wait("Anki answers", deck)["due"] == 0)
expect("the health check is good", docker("exec", ADDON, "python", "/start.py", "check") == "")
expect("Home Assistant sees the screen", peer("172.30.32.2") == "200 RFB")
expect("another add-on does not", peer("172.30.33.9") == "403 refused")
users = docker("exec", ADDON, "sh", "-c",
               "for d in /proc/[0-9]*; do echo $(cat $d/comm) $(awk '/^Uid/{print $2}' $d/status); done 2>/dev/null")
roots = {x.split()[0] for x in users.splitlines() if x.split()[-1] == "0"}
expect(f"only the starter runs as root {sorted(roots)}", roots <= {"tini", "python", "sh", "cat", "awk"}
       and any(x.endswith(" 1000") for x in users.splitlines()) and any(x.endswith(" 1001") for x in users.splitlines()))
expect("the time zone arrives", "+01" in docker("exec", "-u", "anki", ADDON, "date", "+%z %Z")
       or "+02" in docker("exec", ADDON, "date", "+%z"))
expect("no secret in the log", token not in docker("logs", ADDON, both=True))
if not KEEP:
    began = time.time()
    docker("stop", "-t", "30", ADDON)
    code = docker("inspect", "-f", "{{.State.ExitCode}}", ADDON)
    expect(f"it stops cleanly ({time.time() - began:.0f} s, code {code})", code == "0")
    docker("start", ADDON)
    again = wait("Home Assistant is told again", lambda: docker("logs", BOSS).count("anki_coach") >= 2)
    expect("the token is the same after a restart", again and told()["anki_coach"]["token"] == token)
    clean()
print("all good")
