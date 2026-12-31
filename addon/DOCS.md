# Anki Study Coach

## Set up

1. Start the add-on and open **Anki** in the sidebar.
2. Click **Sync**, sign in to AnkiWeb, and choose **Download**. Never choose Upload there: it would
   replace the deck on AnkiWeb.
3. Install the *Anki Study Coach* integration with HACS (see the
   [README](https://github.com/Amantux/anki-coach)) and restart Home Assistant.
4. In **Settings > Devices & services**, two discovered cards are waiting:
   - **Anki Study Coach**: choose the phones to nudge. This gives you the sensors and nudges.
   - **Model Context Protocol**: lets Assist use your deck. Then choose *hsk-deck* in the settings of
     your conversation agent.

There is no address or token to fill in.

## Good to know

- Your deck is only read. The add-on syncs with AnkiWeb like any other computer of yours.
- Your AnkiWeb sign-in and a copy of your deck are in the add-on's data, so also in Home Assistant's
  backups of it.
- To use the deck from Claude Code: set your own `mcp_token` (20 or more letters and digits), give port 8790 a number under *Network*,
  restart, and connect to `http://<home assistant>:<port>/mcp` with the header `Authorization: Bearer <token>`.
  It is not encrypted: keep it inside your home network.
