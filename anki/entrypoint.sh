#!/bin/bash
set -e
[ -w /data ] || { echo "/data is not writable for uid 1000" >&2; exit 1; }
rm -f /tmp/.X1-lock
Xvfb :1 -screen 0 1200x850x24 -nolisten tcp &
sleep 1
openbox &
x11vnc -storepasswd "$VNC_PASSWORD" /tmp/vncpw >/dev/null 2>&1
x11vnc -display :1 -rfbauth /tmp/vncpw -localhost -forever -shared -quiet -bg >/dev/null 2>&1
websockify --web /usr/share/novnc 6080 localhost:5900 >/dev/null 2>&1 &
python /prepare.py
exec anki -b /data -p "User 1"
