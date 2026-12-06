"""One-time helper: get a YouTube refresh token from a phone, no browser redirect needed (device flow).

Usage in Codespaces:
  YT_CLIENT_ID=... YT_CLIENT_SECRET=... python scripts/get_refresh_token.py
Open the link it prints, enter the code, approve, and copy the refresh token it prints at the end.
The OAuth client must be of type "TVs and Limited Input devices".
"""
import json
import os
import time
import urllib.parse
import urllib.request

CID, SEC = os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"]


def post(url, data):
    req = urllib.request.Request(url, urllib.parse.urlencode(data).encode())
    return json.loads(urllib.request.urlopen(req).read())


d = post("https://oauth2.googleapis.com/device/code", {"client_id": CID, "scope": "https://www.googleapis.com/auth/youtube"})
print("\n1) Open:", d["verification_url"], "\n2) Enter the code:", d["user_code"], "\n")
while True:
    time.sleep(d.get("interval", 5))
    try:
        t = post("https://oauth2.googleapis.com/token", {
            "client_id": CID, "client_secret": SEC, "device_code": d["device_code"],
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
    except urllib.error.HTTPError as e:
        body = json.loads(e.read())
        if body.get("error") in ("authorization_pending", "slow_down"):
            continue
        raise SystemExit(body)
    print("REFRESH TOKEN:\n" + t["refresh_token"])
    break
