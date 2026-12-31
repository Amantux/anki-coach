"""Write .env with fresh random secrets. Does nothing if it exists."""
import os
import secrets

if os.path.exists(".env"):
    raise SystemExit(".env exists already: nothing changed")
text = open(".env.example").read()
for name, value in (("MCP_TOKEN", secrets.token_urlsafe(32)), ("ANKICONNECT_KEY", secrets.token_urlsafe(32)),
                    ("VNC_PASSWORD", secrets.token_hex(4))):       # VNC reads 8 characters
    text = text.replace(f"\n{name}=\n", f"\n{name}={value}\n")
with os.fdopen(os.open(".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
    f.write(text)
print("wrote .env")
