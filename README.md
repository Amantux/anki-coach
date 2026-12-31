# HSK deck MCP server

Lets Claude or Home Assistant read your Anki deck for HSK 1 to 3: progress per level, missing
words, weak words, lesson material, search, and likely mistakes. **It only reads.** Editing,
and quizzes that count as reviews, come next.

- `anki/`: the real Anki app on a virtual screen, with AnkiConnect. It syncs with AnkiWeb like any
  other computer of yours; AnkiWeb does not allow third-party clients.
- `server/`: the MCP server. It syncs before answering, at most every 5 minutes.

## Start

    python3 setup.py            # once: writes .env with fresh secrets
    docker compose up -d --build

Sign in to AnkiWeb once, on Anki's own screen. It listens on this machine only, so from your computer:

    ssh -L 6085:127.0.0.1:6085 <this server>

Open http://127.0.0.1:6085/vnc.html (password: `VNC_PASSWORD` in `.env`), click **Sync**, sign in, and
choose **Download**. Never choose Upload there: it would replace what is on AnkiWeb.

## Connect

Claude Code on this machine:

    claude mcp add --scope user --transport http hsk http://127.0.0.1:8790/mcp \
      --header "Authorization: Bearer $(grep ^MCP_TOKEN= .env | cut -d= -f2)"

Home Assistant: set `MCP_BIND` in `.env` to this server's address in your home network, run
`docker compose up -d`, then add the integration **Model Context Protocol** with the address
`http://<server>:8790/<MCP_TOKEN>/mcp`. Plain HTTP: keep it inside the home network.

## Test

    python -m pytest tests/test_server.py      # needs pytest, httpx, mcp, uvicorn; not the anki package

`tests/seed.py` fills an empty test Anki with a made-up deck, and `tests/try_mcp.py` asks a running
server everything. Word lists: drkameleon/complete-hsk-vocabulary (MIT; definitions from
CC-CEDICT), commit ca50123.
