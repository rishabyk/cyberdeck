import os
import secrets

# Copy this file to backend/secrets_config.py and set your own 8-digit PIN.
# Never commit backend/secrets_config.py to version control.
EDITOR_PIN = os.environ.get("CYBERDECK_EDITOR_PIN", "00000000")

# Cryptographic key for signing/managing local editor sessions
SESSION_SECRET = os.environ.get("CYBERDECK_SESSION_SECRET") or secrets.token_hex(32)
