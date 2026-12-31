# Anki Study Coach

An MCP server and a Home Assistant integration for your Mandarin deck.

Lets Claude or Home Assistant read your Anki deck for HSK 1 to 3: progress per level, missing
words, weak words, lesson material, search, and likely mistakes. A coach nudges you on your phone
when cards are waiting. **Your deck is only read.** Editing, and quizzes that count as reviews, come next.

- `anki/`: the real Anki app on a virtual screen, with AnkiConnect. It syncs with AnkiWeb like any
  other computer of yours; AnkiWeb does not allow third-party clients.
- `server/`: the MCP server. It syncs before answering, at most every 5 minutes.

## Start

    git clone https://github.com/Amantux/anki-coach && cd anki-coach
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

## Home Assistant

The *Anki Study Coach* integration shows your deck (cards due, streak, HSK progress, word of the day),
nudges your phone, and gives the tools to Assist. Tested with Home Assistant 2026.12.

1. In `.env`: `MCP_BIND=` the address of this machine in your network, and `TZ=` your time zone (Anki
   uses it to know when your day starts). Then `docker compose up -d`.
2. In HACS: ⋮ > Custom repositories, add `https://github.com/Amantux/anki-coach` as an *Integration*,
   download *Anki Study Coach*, and restart Home Assistant. Without HACS: copy
   `custom_components/anki_coach` to `config/custom_components/`.
3. Settings > Devices & services > Add integration > *Anki Study Coach*. Give the address
   (`http://<this machine>:8797`) and the token (`MCP_TOKEN` in `.env`), and choose your phones.
4. For Assist: choose *hsk-deck* in the settings of your conversation agent.

It nudges at 12:30 and 19:30, only when cards are waiting, and takes the nudge back once they are done.
Say "remind me at 8 instead" or "no nudges this weekend" to change that.

For automations: the event *Nudge*, the switch *Nudges*, the button *Nudge me now*, and the actions
`anki_coach.lesson`, `weak_words`, `missing_words` and `find_cards`, which give data back.

Good to know: Home Assistant's own MCP integration only takes an address, so for Assist the token is part
of it, and it can show up in Home Assistant's log when the server fails. If it gets out, put a new
`MCP_TOKEN` in `.env`, restart, and use *Reconfigure*; Assist follows. Removing the integration also
removes that MCP entry.

## Test

    python -m pytest tests/test_server.py tests/test_coach.py      # needs pytest, httpx, mcp, uvicorn; not the anki package

`tests/seed.py` fills an empty test Anki with a made-up deck, and `tests/try_mcp.py` asks a running
server everything. Word lists: see `server/data/NOTICE.md`.
