"""ASGI-Probe im Image mit leerer SQLite-Datenbank und ohne Netz."""

import asyncio
import os
import sys
from tempfile import TemporaryDirectory


async def pruefen(pfad):
    from app.main import app

    async def abruf(ziel, status):
        antwort = []

        async def senden(teil):
            antwort.append(teil)

        async def empfangen():
            return {"type": "http.request", "body": b""}

        await app({
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
            "method": "GET", "scheme": "http", "http_version": "1.1",
            "path": ziel, "query_string": b"",
            "headers": [(b"authorization", b"Bearer invalid")],
        }, empfangen, senden)
        assert antwort[0]["status"] == status, (ziel, antwort[0]["status"])
        return b"".join(teil.get("body", b"") for teil in antwort)

    async with app.router.lifespan_context(app):
        await abruf("/health/ready", 200)
        await abruf(pfad, 401)
        assert b"http_requests_total" in await abruf("/metrics", 200)


if __name__ == "__main__":
    with TemporaryDirectory() as ort:
        os.environ.update(DATABASE_URL=f"sqlite:///{ort}/test.db", JWT_SECRET="build-test",
                          ANHANG_VERZEICHNIS=ort)
        asyncio.run(pruefen(sys.argv[1]))
