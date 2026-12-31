# HSK deck MCP server

Lets Claude or Home Assistant read your Anki deck for HSK 1 to 3: progress per level, missing
words, weak words, lesson material, search, and likely mistakes. A coach nudges you on your phone
when cards are waiting. **Your deck is only read.** Editing, and quizzes that count as reviews, come next.

- `anki/`: the real Anki app on a virtual screen, with AnkiConnect. It syncs with AnkiWeb like any
  other computer of yours; AnkiWeb does not allow third-party clients.
- `server/`: the MCP server. It syncs before answering, at most every 5 minutes.

## Start

    python3 setup.py            # once: writes .env with fresh secrets; then set TZ in it
    docker compose up -d --build

Sign in to AnkiWeb once, on Anki's own screen. It listens on this machine only, so from your computer:

    ssh -L 6085:127.0.0.1:6085 <this server>

Open http://127.0.0.1:6085/vnc.html (password: `VNC_PASSWORD` in `.env`), click **Sync**, sign in, and
choose **Download**. Never choose Upload there: it would replace what is on AnkiWeb.

## Connect

Claude Code on this machine:

    claude mcp add --scope user --transport http hsk http://127.0.0.1:8797/mcp \
      --header "Authorization: Bearer $(grep ^MCP_TOKEN= .env | cut -d= -f2)"

Home Assistant: set `MCP_BIND` in `.env` to this server's address in your home network, run
`docker compose up -d`, then add the integration **Model Context Protocol** with the address
`http://<server>:8797/<MCP_TOKEN>/mcp`. Plain HTTP: keep it inside the home network.

## Nudges on your phone

Home Assistant only receives them, so it needs no access to this server.

1. Copy `homeassistant/hsk_nudge.yaml` to `config/blueprints/automation/hsk/` in Home Assistant, then
   Developer tools > YAML > reload automations.
2. Settings > Automations > Blueprints > *HSK study nudge*: choose your phone and make up a long
   random webhook ID (`python3 -c "import secrets; print(secrets.token_urlsafe(24))"`).
3. In `.env`: `TZ=` your time zone, and `HA_WEBHOOK_URL=http://<home assistant>:8123/api/webhook/<webhook ID>`.
4. `docker compose up -d`, then ask Claude to "nudge me now".

It nudges at 12:30 and 19:30, only when cards are waiting, and takes the nudge back once they are done.
Just say "remind me at 8 instead" or "no nudges this weekend".

## Test

    python -m pytest tests/test_server.py tests/test_coach.py      # needs pytest, httpx, mcp, uvicorn; not the anki package

`tests/seed.py` fills an empty test Anki with a made-up deck, and `tests/try_mcp.py` asks a running
server everything. Word lists: drkameleon/complete-hsk-vocabulary (MIT; definitions from
CC-CEDICT), commit ca50123.
