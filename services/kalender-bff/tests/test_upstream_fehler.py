"""Ein nicht erreichbarer Kalender ist 502, auch wenn schon gate-login scheitert (12.12.).

gate-login laeuft beim Betreten von `authed_kalender_client` und lag vor dem try in
`upstream()`: ein toter Kalender wurde dort zum rohen 500.
"""
import asyncio
import os
import unittest

os.environ.setdefault("JWT_SECRET", "test-secret-nur-fuer-den-testlauf")
os.environ.setdefault("ALLOWED_SUBS", "owner-sub")
os.environ.setdefault("KALENDER_TENANT_SECRET", "test-tenant-geheimnis")

from fastapi import HTTPException  # noqa: E402

from app import upstream as up  # noqa: E402
from app.config import settings  # noqa: E402


class UpstreamFehler(unittest.TestCase):
    def test_toter_kalender_beim_gate_login_ist_502(self):
        alt = settings.kalender_base_url
        # Port 9 (discard) ist auf dem Pruefwirt zu: Verbindung abgelehnt.
        settings.kalender_base_url = "http://127.0.0.1:9"
        try:
            async def aufruf():
                up.current_owner_sub.set("owner-sub")
                await up.upstream("GET", "/api/events")

            with self.assertRaises(HTTPException) as fang:
                asyncio.run(aufruf())
        finally:
            settings.kalender_base_url = alt
        self.assertEqual(fang.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
