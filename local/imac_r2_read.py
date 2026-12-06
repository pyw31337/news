"""Read only NewsBoard R2 through the existing Wrangler account session."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import subprocess
import tomllib
from urllib.request import HTTPRedirectHandler, Request, build_opener

CLOUDFLARE = "https://api.cloudflare.com/client/v4/"


class KeepRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request_headers():
    locations = [Path.home() / ".wrangler/config/default.toml",
                 Path.home() / "Library/Preferences/.wrangler/config/default.toml"]
    config_path = next(p for p in locations if p.is_file())
    config = tomllib.loads(config_path.read_text())
    expires = datetime.fromisoformat(config["expiration_time"].replace("Z", "+00:00"))
    if expires <= datetime.now(timezone.utc) + timedelta(minutes=5):
        # Let the existing Wrangler session refresh using its normal auth flow.
        subprocess.run(
            ["npx", "--offline", "--yes", "wrangler@4", "whoami"],
            check=True, timeout=45, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        config = tomllib.loads(config_path.read_text())
    return {"Authorization": "Bearer " + config["oauth_token"], "User-Agent": "newsboard-imac-ledger-recovery", "Accept-Encoding": "identity"}


def request(path, headers, body=None):
    request_headers = headers if body is None else {**headers, "Content-Type": "application/json"}
    return build_opener(KeepRedirect).open(
        Request(CLOUDFLARE + path, headers=request_headers, data=body), timeout=30,
    )


def read_json(path, headers):
    with request(path, headers) as response:
        return json.load(response)
