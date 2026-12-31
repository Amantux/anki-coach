# HSK deck MCP server (parked 2026-12-31)

Lets Claude or Home Assistant read an Anki deck for HSK 1 to 3. Read-only first; editing,
quizzes and lessons were to follow.

State: code written, **never run**: the containers were not fully built and there are no tests.

- `anki/`: the real Anki app on a virtual screen, with AnkiConnect. It syncs with AnkiWeb as
  a normal device; AnkiWeb does not allow third-party clients.
- `server/`: the MCP server. Token in the header (Claude) or in the address (Home Assistant).
- `server/data/`: HSK word lists from drkameleon/complete-hsk-vocabulary (MIT; definitions from
  CC-CEDICT), commit ca50123.

Next: `docker compose build`, try it with a made-up deck, write tests, then sign in to AnkiWeb
at http://127.0.0.1:6085/vnc.html.
