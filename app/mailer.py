"""Send mail through Gmail SMTP (app password). Never logs the password."""
from __future__ import annotations

import smtplib
import socket
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Optional

from .config import Env


class _SSL4(smtplib.SMTP_SSL):
    """SMTP over implicit TLS that connects over IPv4 only (some hosts have no IPv6 route)."""

    def _get_socket(self, host, port, timeout):
        ip = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
        raw = socket.create_connection((ip, port), timeout, self.source_address)
        return self.context.wrap_socket(raw, server_hostname=self._host)


class _STARTTLS4(smtplib.SMTP):
    def _get_socket(self, host, port, timeout):
        ip = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
        return socket.create_connection((ip, port), timeout, self.source_address)

    def connect_secure(self):
        self.ehlo()
        self.starttls(context=ssl.create_default_context())
        self.ehlo()


def _deliver(env: Env, m: EmailMessage) -> None:
    """Try Gmail on 465 (TLS) and then 587 (STARTTLS). Both failing is reported together."""
    errors = []
    try:
        with _SSL4("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as s:
            s.login(env.gmail_address, env.gmail_app_password)
            s.send_message(m)
        return
    except smtplib.SMTPAuthenticationError:
        raise
    except (OSError, smtplib.SMTPException) as e:
        errors.append(f"465: {type(e).__name__}: {e}")
    try:
        with _STARTTLS4("smtp.gmail.com", 587, timeout=30) as s:
            s.connect_secure()
            s.login(env.gmail_address, env.gmail_app_password)
            s.send_message(m)
        return
    except smtplib.SMTPAuthenticationError:
        raise
    except (OSError, smtplib.SMTPException) as e:
        errors.append(f"587: {type(e).__name__}: {e}")
    raise OSError("SMTP unreachable on both ports (hosting may block outbound mail). " + " | ".join(errors))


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
    if smtp_factory is not None:                      # tests inject a fake server
        with smtp_factory() as s:
            s.login(env.gmail_address, env.gmail_app_password)
            s.send_message(m)
    else:
        _deliver(env, m)
    return m["Message-ID"]
