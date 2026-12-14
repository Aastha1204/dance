import socket
import threading

from app.core.config import settings
from app.services.email import send_email


class FakeSMTP:
    """Minimal plain-text SMTP server that records the DATA of one message."""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        self.data = ""
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        conn, _ = self.sock.accept()
        f = conn.makefile("rwb")
        w = lambda s: (f.write(s.encode() + b"\r\n"), f.flush())  # noqa: E731
        w("220 fake ESMTP")
        in_data = False
        while True:
            raw = f.readline()
            if not raw:  # EOF (a blank line inside DATA is legitimate)
                break
            line = raw.decode().rstrip("\r\n")
            if in_data:
                if line == ".":
                    in_data = False
                    w("250 queued")
                else:
                    self.data += line + "\n"
                continue
            cmd = line.upper()
            if cmd.startswith("EHLO"):
                w("250 fake")  # no STARTTLS offered
            elif cmd.startswith("DATA"):
                in_data = True
                w("354 go")
            elif cmd.startswith("QUIT"):
                w("221 bye")
                break
            else:
                w("250 ok")
        conn.close()


def test_simulated_without_host(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", None)
    assert send_email("a@b.test", "s", "b").status == "simulated"


def test_sends_via_smtp_when_no_auth(monkeypatch):
    srv = FakeSMTP()
    monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "SMTP_PORT", srv.port)
    monkeypatch.setattr(settings, "SMTP_USER", None)
    r = send_email("student@mail.test", "Class reminder", "See you at 6pm")
    srv.thread.join(5)
    assert r.status == "sent" and r.provider == "smtp"
    assert "Subject: Class reminder" in srv.data and "See you at 6pm" in srv.data


def test_refuses_credentials_without_starttls(monkeypatch):
    srv = FakeSMTP()
    monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "SMTP_PORT", srv.port)
    monkeypatch.setattr(settings, "SMTP_USER", "user")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "pw")
    r = send_email("student@mail.test", "s", "b")
    assert r.status == "failed" and "STARTTLS" in (r.error or "")


def test_unreachable_server_is_retryable_failure(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "SMTP_PORT", 1)
    monkeypatch.setattr(settings, "SMTP_USER", None)
    r = send_email("a@b.test", "s", "b")
    assert r.status == "failed" and r.retryable
