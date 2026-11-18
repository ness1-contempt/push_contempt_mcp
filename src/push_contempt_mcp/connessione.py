"""Settings of the connection to the WordPress site.

TLS certificates are always verified, as for any HTTPS client. Only a development site
with a self-signed certificate (e.g. https://localhost) needs `WP_VERIFY_TLS=0` in `.env`:
never on a real site, because the Application Password would travel without checking
who is on the other side.
"""

import os

from dotenv import load_dotenv

load_dotenv()


def verifica_tls() -> bool:
    """False only if `WP_VERIFY_TLS` is 0/false/no (development with a self-signed certificate)."""
    return os.environ.get("WP_VERIFY_TLS", "1").strip().lower() not in ("0", "false", "no")
