# Three images: "anki" and "server" for compose.yaml, and "addon" with both for Home Assistant.
FROM python:3.12-slim-trixie AS anki
# Anki Desktop on a virtual screen, with AnkiConnect. The screen is reachable over noVNC
# for the one-time AnkiWeb sign-in. The last line of packages is what Qt needs on aarch64.
RUN apt-get update && apt-get install -y --no-install-recommends \
      git ca-certificates xvfb openbox x11vnc novnc websockify tini fonts-noto-cjk locales \
      libgl1 libegl1 libglib2.0-0t64 libdbus-1-3 libnss3 libasound2t64 libxkbcommon-x11-0 libxcomposite1 \
      libxdamage1 libxrandr2 libxtst6 libxkbfile1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 \
      libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxi6 \
      libminizip1t64 libopus0 libsnappy1v5 libwebpmux3 \
    && sed -i 's/# en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen && locale-gen
RUN pip install --no-cache-dir "aqt[qt6]==26.11" "anki==26.11"
RUN git clone -q https://github.com/FooSoft/anki-connect /opt/ac \
    && git -C /opt/ac checkout -q ae5579e797fcce724afc1b72f6460e591f1f6c1b
RUN useradd -m -u 1000 anki && mkdir /data && chown anki /data
COPY anki/entrypoint.sh anki/prepare.py /
USER anki
# The last one: Docker gives a container little shared memory, and an add-on cannot ask for more.
ENV LANG=en_US.UTF-8 DISPLAY=:1 HOME=/home/anki QTWEBENGINE_DISABLE_SANDBOX=1 \
    QTWEBENGINE_CHROMIUM_FLAGS=--disable-dev-shm-usage
VOLUME /data
ENTRYPOINT ["tini", "-g", "--", "bash", "/entrypoint.sh"]

FROM python:3.12-slim-trixie AS server
RUN python -m venv /opt/server \
    && /opt/server/bin/pip install --no-cache-dir mcp==2.4.1 httpx==0.28.1 uvicorn websockets tzdata \
    && useradd -u 1000 app && mkdir /state && chown app /state
WORKDIR /app
COPY server/ ./
USER app
VOLUME /state
CMD ["/opt/server/bin/python", "server.py"]

FROM anki AS addon
USER root
RUN useradd -u 1001 app
COPY --from=server /opt/server /opt/server
COPY server/ /app/
COPY addon/start.py /
HEALTHCHECK --interval=60s --start-period=120s --timeout=10s CMD ["python", "/start.py", "check"]
# start.py runs as root to own /data; Anki and the server run as users of their own.
ENTRYPOINT ["tini", "--", "python", "/start.py"]
