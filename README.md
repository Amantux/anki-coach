# Anki Study Coach

An MCP server and a Home Assistant integration for your Mandarin deck.

Lets Claude or Home Assistant read your Anki deck for HSK 1 to 3: progress per level, missing
words, weak words, lesson material, search, and likely mistakes. A coach nudges you on your phone
when cards are waiting. **Your deck is only read.** Editing, and quizzes that count as reviews, come next.

- `anki/`: the real Anki app on a virtual screen, with AnkiConnect. It syncs with AnkiWeb like any
  other computer of yours; AnkiWeb does not allow third-party clients.
- `addon/`: both in one, as a Home Assistant add-on. `custom_components/`: the integration.
- `server/`: the MCP server. It syncs before answering, at most every 5 minutes.

## Home Assistant, all by itself

For Home Assistant with add-ons (OS or Supervised), on amd64 or aarch64 (like a Raspberry Pi 4 or 5):

1. [![Add the add-on repository](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FAmantux%2Fanki-coach)
   then install and start **Anki Study Coach**.
2. Open **Anki** in the sidebar, click **Sync**, sign in to AnkiWeb, and choose **Download**. Never
   choose Upload there: it would replace what is on AnkiWeb.
3. [![Add the integration to HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Amantux&repository=anki-coach&category=integration)
   then download it and restart Home Assistant.
4. Settings > Devices & services shows two discovered cards. **Anki Study Coach**: choose your phones.
   **Model Context Protocol**: gives the deck to Assist; then choose *hsk-deck* in the settings of your
   conversation agent.

There is no address, token or time zone to fill in.

## What you get

Your deck in Home Assistant (cards due, streak, HSK progress, word of the day), nudges on your phone, and
the tools for Assist.

It nudges at 12:30 and 19:30, only when cards are waiting, and takes the nudge back once they are done.
Say "remind me at 8 instead" or "no nudges this weekend" to change that.

For automations: the event *Nudge*, the switch *Nudges*, the button *Nudge me now*, and the actions
`anki_coach.lesson`, `weak_words`, `missing_words` and `find_cards`, which give data back.

## Without the add-on: Docker Compose

    git clone https://github.com/Amantux/anki-coach && cd anki-coach
    python3 setup.py            # once: writes .env with fresh secrets; then set TZ in it
    docker compose up -d --build

Sign in to AnkiWeb once, on Anki's own screen. It listens on this machine only, so from your computer:

    ssh -L 6085:127.0.0.1:6085 <this server>

Open http://127.0.0.1:6085/vnc.html (password: `VNC_PASSWORD` in `.env`), click **Sync**, sign in, and
choose **Download**. Never choose Upload there: it would replace what is on AnkiWeb.

### Connect Claude Code

Claude Code on this machine:

    claude mcp add --scope user --transport http hsk http://127.0.0.1:8797/mcp \
      --header "Authorization: Bearer $(grep ^MCP_TOKEN= .env | cut -d= -f2)"

### Connect Home Assistant

Tested with Home Assistant 2026.12.

1. In `.env`: `MCP_BIND=` the address of this machine in your network, and `TZ=` your time zone (Anki
   uses it to know when your day starts). Then `docker compose up -d`.
2. In HACS: ⋮ > Custom repositories, add `https://github.com/Amantux/anki-coach` as an *Integration*,
   download *Anki Study Coach*, and restart Home Assistant. Without HACS: copy
   `custom_components/anki_coach` to `config/custom_components/`.
3. Settings > Devices & services > Add integration > *Anki Study Coach*. Give the address
   (`http://<this machine>:8797`) and the token (`MCP_TOKEN` in `.env`), and choose your phones.
4. For Assist: choose *hsk-deck* in the settings of your conversation agent.

Good to know: Home Assistant's own MCP integration only takes an address, so for Assist the token is part
of it, and it can show up in Home Assistant's log when the server fails. If it gets out, put a new
`MCP_TOKEN` in `.env`, restart, and use *Reconfigure*; Assist follows. Removing the integration also
removes that MCP entry.

## Test

    python -m pytest tests      # needs pytest, httpx, mcp, uvicorn; not the anki package

`tests/try_addon.py <image>` runs the add-on image with a stand-in Supervisor. `tests/seed.py` fills an empty test Anki with a made-up deck, and `tests/try_mcp.py` asks a running
server everything. Word lists: see `server/data/NOTICE.md`.
