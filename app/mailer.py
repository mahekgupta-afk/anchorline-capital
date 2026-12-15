"""Send mail through Gmail SMTP (app password). Never logs the password."""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Optional

from .config import Env


def send_email(env: Env, to: str, subject: str, body: str, in_reply_to: Optional[str] = None,
               smtp_factory=None) -> str:
    if not (env.gmail_address and env.gmail_app_password):
        raise RuntimeError("GMAIL_ADDRESS / GMAIL_APP_PASSWORD not set")
    m = EmailMessage()
    m["From"] = f"Anchorline Capital <{env.gmail_address}>"
    m["To"] = to
    m["Subject"] = subject
    m["Date"] = formatdate(localtime=False)
    m["Message-ID"] = make_msgid(domain=env.gmail_address.split("@")[-1])
    if in_reply_to:
        m["In-Reply-To"] = in_reply_to
        m["References"] = in_reply_to
    m.set_content(body)
    factory = smtp_factory or (lambda: smtplib.SMTP_SSL("smtp.gmail.com", 465,
                                                       context=ssl.create_default_context(), timeout=30))
    with factory() as s:
        s.login(env.gmail_address, env.gmail_app_password)
        s.send_message(m)
    return m["Message-ID"]
