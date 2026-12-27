"""Send mail through the person's own mail account (SMTP), for `email.send`.

Settings come from the environment (the secrets file): SMTP_USER (the address), SMTP_PASSWORD (for
most providers an app password), and SMTP_HOST / SMTP_PORT / SMTP_FROM when they can't be told
from the address. The connection is always encrypted, except to this computer.
"""

from __future__ import annotations

import contextlib
import mimetypes
import os
import smtplib
import ssl
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formatdate, parseaddr
from typing import Any

from agentline.errors import AgentlineError, PermanentError

TIMEOUT = 30.0
_TYPES = {  # not known on every computer
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "md": "text/markdown",
}
LOCAL = ("localhost", "127.0.0.1", "::1")
HOSTS = {
    "gmail.com": "smtp.gmail.com",
    "googlemail.com": "smtp.gmail.com",
    "icloud.com": "smtp.mail.me.com",
    "me.com": "smtp.mail.me.com",
    "mac.com": "smtp.mail.me.com",
    "yahoo.com": "smtp.mail.yahoo.com",
    "fastmail.com": "smtp.fastmail.com",
    "outlook.com": "smtp-mail.outlook.com",
    "hotmail.com": "smtp-mail.outlook.com",
    "live.com": "smtp-mail.outlook.com",
    "zoho.com": "smtp.zoho.com",
    "aol.com": "smtp.aol.com",
    "gmx.com": "mail.gmx.com",
}


class MailError(PermanentError):
    pass


class MailRetry(AgentlineError):
    pass


def host_for(address: str) -> str | None:
    return HOSTS.get(address.rpartition("@")[2].strip().lower())


@dataclass
class MailAccount:
    user: str
    password: str = field(repr=False)
    host: str
    port: int
    sender: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> MailAccount:
        env = os.environ if env is None else env
        user = (env.get("SMTP_USER") or "").strip()
        password = (env.get("SMTP_PASSWORD") or "").strip()
        host = (env.get("SMTP_HOST") or "").strip() or host_for(user) or ""
        if not host:
            raise MailError("Email isn't connected on this computer.")
        if host not in LOCAL and not (user and password):
            raise MailError("Email isn't connected on this computer.")
        try:
            port = int(env.get("SMTP_PORT") or 587)
        except ValueError:
            raise MailError("The mail server's port must be a number, like 587.") from None
        sender = (env.get("SMTP_FROM") or user).strip()
        if "@" not in parseaddr(sender)[1]:
            raise MailError("The address to send from isn't an email address.")
        return cls(user, password, host, port, sender)

    @contextlib.contextmanager
    def connect(self) -> Iterator[smtplib.SMTP]:
        """A signed-in connection. Nothing has been sent when this raises."""
        local = self.host in LOCAL
        tls = ssl.create_default_context()
        try:
            if self.port == 465:
                server: smtplib.SMTP = smtplib.SMTP_SSL(
                    self.host, self.port, timeout=TIMEOUT, context=tls
                )
            else:
                server = smtplib.SMTP(self.host, self.port, timeout=TIMEOUT)
        except OSError as e:
            raise MailRetry(f"Couldn't reach the mail server {self.host}: {e}") from None
        try:
            try:
                if self.port != 465 and not local:
                    server.starttls(context=tls)
                if self.user and self.password:
                    server.login(self.user, self.password)
            except smtplib.SMTPAuthenticationError:
                raise MailError(
                    f"{self.host} didn't accept the address and password. Most providers need an "
                    "app password, not the one you sign in with."
                ) from None
            except smtplib.SMTPNotSupportedError:
                raise MailError(f"{self.host} doesn't offer an encrypted connection.") from None
            except (smtplib.SMTPException, OSError) as e:
                raise MailRetry(f"The mail server {self.host} didn't answer: {e}") from None
            yield server
        finally:
            with contextlib.suppress(Exception):
                server.quit()


def message(
    account: MailAccount,
    to: list[str],
    subject: str,
    text: str,
    message_id: str,
    file: tuple[str, bytes] | None = None,
) -> EmailMessage:
    m = EmailMessage()
    m["From"] = account.sender
    m["To"] = ", ".join(to)
    m["Subject"] = subject
    m["Date"] = formatdate(localtime=True)
    m["Message-ID"] = message_id
    m.set_content(text)
    if file is not None:
        name, data = file
        kind, _ = mimetypes.guess_type(name)
        main, _, sub = (_TYPES.get(name.rpartition(".")[2]) or kind or "").partition("/")
        if main and sub:
            m.add_attachment(data, maintype=main, subtype=sub, filename=name)
        else:
            m.add_attachment(data, maintype="application", subtype="octet-stream", filename=name)
    return m


def send(server: smtplib.SMTP, m: EmailMessage) -> dict[str, Any]:
    try:
        refused = server.send_message(m)
    except smtplib.SMTPRecipientsRefused as e:
        raise MailError(f"The mail server refused the address: {', '.join(e.recipients)}") from None
    except (smtplib.SMTPSenderRefused, smtplib.SMTPDataError) as e:
        raise MailError(f"The mail server refused the message: {e}") from None
    return {"refused": sorted(refused)}
