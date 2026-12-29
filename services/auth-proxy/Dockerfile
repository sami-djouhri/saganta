FROM python:3.13-slim
RUN apt-get update \
 && apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

RUN useradd -u 10001 -m -d /home/appuser appuser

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
# Rechte im Quellbaum wandern durch COPY ins Image: eine ACL gibt neuen
# Dateien dort 660, und der Dienst laeuft als appuser. Ohne diese Zeile
# stirbt er beim Import an der eigenen Anwendung. Grosses X setzt das
# Ausfuehrrecht nur bei Verzeichnissen.
RUN chmod -R a+rX /app

# Der Paketmanager samt eingebetteten Bibliotheken wird nur beim Bau gebraucht.
RUN python -m pip check && python -m pip uninstall -y pip
USER appuser
RUN JWT_SECRET=build-test python - <<'PY'
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as client:
    assert client.get("/health").status_code == 200
    assert client.get("/kalender/test", headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert "http_requests_total" in client.get("/metrics").text
PY
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
