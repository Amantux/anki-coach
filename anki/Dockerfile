FROM python:3.12-slim-bookworm
# Anki Desktop on a virtual screen, with AnkiConnect. The screen is reachable over noVNC
# for the one-time AnkiWeb sign-in.
RUN apt-get update && apt-get install -y --no-install-recommends \
      git ca-certificates xvfb openbox x11vnc novnc websockify tini fonts-noto-cjk locales \
      libgl1 libegl1 libglib2.0-0 libdbus-1-3 libnss3 libasound2 libxkbcommon-x11-0 libxcomposite1 \
      libxdamage1 libxrandr2 libxtst6 libxkbfile1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 \
      libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxi6 \
    && sed -i 's/# en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen && locale-gen
RUN pip install --no-cache-dir "aqt[qt6]==26.11" "anki==26.11"
RUN git clone -q https://github.com/FooSoft/anki-connect /opt/ac \
    && git -C /opt/ac checkout -q ae5579e797fcce724afc1b72f6460e591f1f6c1b
RUN useradd -m -u 1000 anki && mkdir /data && chown anki /data
COPY entrypoint.sh /entrypoint.sh
COPY prepare.py /prepare.py
USER anki
ENV LANG=en_US.UTF-8 DISPLAY=:1 QTWEBENGINE_DISABLE_SANDBOX=1 HOME=/home/anki
VOLUME /data
ENTRYPOINT ["tini", "-g", "--", "bash", "/entrypoint.sh"]
