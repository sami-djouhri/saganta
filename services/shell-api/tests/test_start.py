from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import Base, app, engine


def test_start_und_metriken():
    with patch.object(Base.metadata, "create_all") as anlegen, patch(
        "app.main.stillgelegte_tabellen_entfernen"
    ) as aufraeumen:
        with TestClient(app) as client:
            anlegen.assert_called_once_with(engine)
            aufraeumen.assert_called_once_with()
            assert client.get("/health").status_code == 200
            assert "http_requests_total" in client.get("/metrics").text
