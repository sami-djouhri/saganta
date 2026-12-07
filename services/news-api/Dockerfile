FROM python:3.13-slim AS base
RUN apt-get update \
 && apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/*

# Homelab-Root (step-ca) im Systemspeicher: llm-gateway spricht TLS auf .20:8448.
# httpx (auch unter dem openai-SDK) nimmt sonst nur certifi; SSL_CERT_FILE zeigt es auf
# den Systemspeicher, der die oeffentlichen CAs weiter enthaelt.
COPY homelab-ca-root.crt /usr/local/share/ca-certificates/homelab-ca-root.crt
RUN update-ca-certificates
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

# ffmpeg: transkodiert die XTTS-WAVs zu MP3 (Podcast-Enclosures mögen MP3).
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

RUN useradd -u 10001 -m -d /home/appuser appuser \
 && mkdir -p /data && chown appuser:appuser /data

WORKDIR /app
COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install .

# Geteilte Bausteine (services/_geteilt) als zweiter Build-Kontext. Jeder Dienst
# baut aus seinem eigenen Verzeichnis, ein COPY ../_geteilt gibt es nicht.
# --no-deps ist Absicht: fastapi/pydantic/python-jose stehen bereits im
# pyproject dieses Dienstes, dort bleibt die Versionswahrheit.
COPY --from=geteilt . /geteilt
RUN pip install --no-deps /geteilt && chmod -R a+rX /geteilt

COPY app ./app
RUN python -m compileall -q "$(python -c 'import sysconfig;print(sysconfig.get_path("stdlib"))')" /geteilt /app
# Neu hinzugefügte Quelldateien können restriktive Host-Mode-Bits tragen (0600) →
# non-root appuser könnte sie sonst nicht importieren. Welt-lesbar erzwingen.
RUN chmod -R a+rX /app

USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
