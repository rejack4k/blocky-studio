import os
import requests

def send(text):
    """Telegram and/or Discord. Never raises: a broken notifier must not break publishing."""
    print("[notify]", text, flush=True)
    try:
        if os.environ.get("TELEGRAM_BOT_TOKEN"):
            requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
                          data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text[:4000]}, timeout=30).raise_for_status()
        if os.environ.get("DISCORD_WEBHOOK_URL"):
            requests.post(os.environ["DISCORD_WEBHOOK_URL"], json={"content": text[:1900]}, timeout=30).raise_for_status()
    except Exception as e:  # do not print the exception text: it can contain the token
        print("[notify] delivery failed:", type(e).__name__)
