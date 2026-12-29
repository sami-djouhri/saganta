FROM python:3.13-slim AS base
RUN apt-get update \
 && apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

RUN useradd -u 10001 -m -d /home/appuser appuser \
 && mkdir -p /data/anhaenge && chown -R appuser:appuser /data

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
RUN chmod -R a+rX /app

# Testlauf beim Bauen, nur auf Wunsch: `docker build --target test .`
# (mit `--build-context geteilt=../_geteilt`). Der normale Bau ueberspringt
# diese Stufe, das Laufzeit-Image enthaelt weder pytest noch tests/.
FROM base AS test
RUN pip install -q pytest httpx
COPY tests ./tests
RUN ALLOW_INSECURE_SECRETS=1 python -m pytest tests -q -p no:cacheprovider

FROM base AS laufzeit
# Der Paketmanager samt eingebetteten Bibliotheken wird nur beim Bau gebraucht.
RUN python -m pip check && python -m pip uninstall -y pip
USER appuser
RUN python - /api/notizbuecher < /geteilt/bauprobe.py
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
