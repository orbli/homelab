"""One-off interactive login that mints the Telegram session for telegram-lexidus.

Run inside a throwaway pod in the cluster (see ../README.md) so Telegram sees the
same egress IP at login and at runtime. Writes /tmp/secret.env, which is piped
straight into `kubectl create secret` and never lands on a workstation disk.
"""

import getpass
import os

from telethon.sessions import StringSession
from telethon.sync import TelegramClient

EXPECTED_USERNAME = os.environ.get("EXPECTED_USERNAME", "elixedus")
# Must match DEVICE in server.py: this is the name shown in Settings > Devices.
DEVICE = dict(device_model="telegram-lexidus-mcp", system_version="k3s", app_version="1")

api_id = int(input("api_id (from my.telegram.org): ").strip())
api_hash = getpass.getpass("api_hash (hidden): ").strip()

# start() prompts for the phone number, the login code Telegram sends to your
# other devices, and the 2FA password if one is set.
with TelegramClient(StringSession(), api_id, api_hash, **DEVICE) as client:
    me = client.get_me()
    if (me.username or "").lower() != EXPECTED_USERNAME.lower():
        client.log_out()
        raise SystemExit(f"logged in as @{me.username}, expected @{EXPECTED_USERNAME}; session revoked")
    session = client.session.save()

fd = os.open("/tmp/secret.env", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    f.write(f"API_ID={api_id}\nAPI_HASH={api_hash}\nSESSION={session}\n")
print(f"OK: logged in as @{me.username}; wrote /tmp/secret.env")
