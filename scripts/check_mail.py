"""Logs in to Gmail SMTP and IMAP. Prints OK/FAILED only, never a secret."""
import os, sys, imaplib, smtplib, ssl
from dotenv import load_dotenv
load_dotenv(".env", override=True)
u, p = os.environ.get("GMAIL_ADDRESS", ""), os.environ.get("GMAIL_APP_PASSWORD", "")
print("GMAIL_ADDRESS:", "set" if u else "MISSING", "| GMAIL_APP_PASSWORD:", f"{len(p)} chars" if p else "MISSING")
try:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=20) as s:
        s.login(u, p)
    print("smtp login: OK")
except Exception as e:
    print("smtp login: FAILED", type(e).__name__, str(e)[:80])
try:
    m = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=20)
    m.login(u, p)
    typ, d = m.select("INBOX", readonly=True)
    print("imap login: OK, inbox messages:", d[0].decode())
    m.logout()
except Exception as e:
    print("imap login: FAILED", type(e).__name__, str(e)[:80])
