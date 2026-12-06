"""Telegram message. Usage: python scripts/notify.py "text"  (reads TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID)."""
import json
import os
import sys
import urllib.request


def send(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("telegram not configured, skipping")
        return
    data = json.dumps({"chat_id": chat, "text": text[:3900], "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data, {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20).read()
    except Exception as exc:
        print("telegram failed:", exc)


if __name__ == "__main__":
    send(sys.argv[1] if len(sys.argv) > 1 else "")
