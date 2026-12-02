FROM python:3.13-slim AS base
# Sicherheitsstand des Basis-Image nachziehen, Begruendung wie in
# services/kontakte-api/Dockerfile (ein `--pull` holt nur ein neueres Bild
# derselben Verspaetung). `upgrade`, nicht `dist-upgrade`.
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

RUN useradd -u 10001 -m -d /home/appuser appuser

WORKDIR /app
COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install .

# Geteilte Bausteine (services/_geteilt) als zweiter Build-Kontext, --no-deps
# wie bei den Schwestern: die Versionswahrheit steht im pyproject hier.
COPY --from=geteilt . /geteilt
RUN pip install --no-deps /geteilt && chmod -R a+rX /geteilt

COPY app ./app
# Bytecode im Image: das rootfs ist zur Laufzeit read-only (siehe kontakte-api).
RUN python -m compileall -q "$(python -c 'import sysconfig;print(sysconfig.get_path("stdlib"))')" /geteilt /app
RUN chmod -R a+rX /app

USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
