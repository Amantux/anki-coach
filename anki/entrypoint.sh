#!/bin/bash
set -e
export ANKI_BASE="${ANKI_BASE:-/data}"
[ -w "$ANKI_BASE" ] || { echo "$ANKI_BASE is not writable for uid 1000" >&2; exit 1; }
# The screen is still there when only Anki itself starts again, as in the add-on.
if ! python -c 'import socket; socket.socket(socket.AF_UNIX).connect("/tmp/.X11-unix/X1")' 2>/dev/null; then
  rm -f /tmp/.X1-lock /tmp/.X11-unix/X1
  Xvfb :1 -screen 0 1200x850x24 -nolisten tcp &
  sleep 1
  openbox &
  if [ -n "$VNC_PASSWORD" ]; then
    x11vnc -storepasswd "$VNC_PASSWORD" /tmp/vncpw >/dev/null 2>&1
    x11vnc -display :1 -rfbauth /tmp/vncpw -localhost -forever -shared -quiet -bg >/dev/null 2>&1
    websockify --web /usr/share/novnc 6080 localhost:5900 >/dev/null 2>&1 &
  else      # the add-on: inside the container only, and screen.py lets only Home Assistant in
    x11vnc -display :1 -nopw -localhost -forever -shared -quiet -bg >/dev/null 2>&1
  fi
fi
python /prepare.py
exec anki -b "$ANKI_BASE"
