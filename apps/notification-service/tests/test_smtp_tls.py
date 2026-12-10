"""SMTP certificate verification with a real loopback STARTTLS connection."""

import socketserver
import ssl
import threading
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from unittest.mock import Mock, patch

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from notifications.mail import _deliver_via_smtp

pytestmark = pytest.mark.unit


@pytest.fixture
def smtp_certificate(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_path = tmp_path / "smtp-cert.pem"
    key_path = tmp_path / "smtp-key.pem"
    cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return cert_path, key_path


@pytest.fixture
def smtp_server(smtp_certificate):
    cert_path, key_path = smtp_certificate
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)
    commands = []

    class StarttlsHandler(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(5)
            self.wfile.write(b"220 localhost test SMTP\r\n")
            while line := self.rfile.readline():
                command = line.split(b" ", 1)[0].strip().upper()
                commands.append(command)
                if command == b"EHLO":
                    self.wfile.write(b"250-localhost\r\n250-STARTTLS\r\n250 AUTH PLAIN\r\n")
                elif command == b"STARTTLS":
                    self.wfile.write(b"220 Begin TLS\r\n")
                    self.rfile.close()
                    self.wfile.close()
                    try:
                        self.connection = context.wrap_socket(self.connection, server_side=True)
                    except ssl.SSLError:
                        return  # Client rejected the certificate; no credentials or DATA follow.
                    self.rfile = self.connection.makefile("rb")
                    self.wfile = self.connection.makefile("wb", buffering=0)
                elif command == b"AUTH":
                    self.wfile.write(b"235 Authenticated\r\n")
                elif command in {b"MAIL", b"RCPT"}:
                    self.wfile.write(b"250 OK\r\n")
                elif command == b"DATA":
                    self.wfile.write(b"354 Send message\r\n")
                    while self.rfile.readline() not in {b".\r\n", b""}:
                        pass
                    self.wfile.write(b"250 Accepted\r\n")
                elif command == b"QUIT":
                    self.wfile.write(b"221 Bye\r\n")
                    return
                else:
                    self.wfile.write(b"500 Unsupported\r\n")

        def finish(self):
            super().finish()
            self.connection.close()

    with socketserver.TCPServer(("127.0.0.1", 0), StarttlsHandler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_address[1], commands
        finally:
            server.shutdown()
            thread.join(timeout=5)
            assert not thread.is_alive()


@pytest.mark.case_id("TC_SEC05_009", "TC_SEC05_010", "TC_SEC05_011")
def test_smtp_client_context_requires_certificate_and_hostname_verification(settings):
    smtp = Mock()
    smtp.__enter__ = Mock(return_value=smtp)
    smtp.__exit__ = Mock(return_value=False)
    smtp.mail.return_value = smtp.rcpt.return_value = smtp.data.return_value = (250, b"ok")
    with patch("notifications.mail.smtplib.SMTP", return_value=smtp):
        _deliver_via_smtp(EmailMessage(), "recipient@example.test", Mock())
    context = smtp.starttls.call_args.kwargs["context"]
    assert context.protocol == ssl.PROTOCOL_TLS_CLIENT
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True


@pytest.mark.case_id("TC_SEC05_009", "TC_SEC05_010", "TC_SEC05_011")
@pytest.mark.parametrize("certificate_case", ["trusted", "untrusted", "wrong_hostname"])
def test_starttls_verifies_certificate_before_credentials_and_data(
    certificate_case, smtp_server, smtp_certificate, tmp_path, monkeypatch, settings
):
    port, commands = smtp_server
    cert_path, _ = smtp_certificate
    monkeypatch.setenv("SSL_CERT_DIR", str(tmp_path))
    monkeypatch.setenv(
        "SSL_CERT_FILE",
        str(tmp_path / "missing-ca.pem") if certificate_case == "untrusted" else str(cert_path),
    )
    settings.SMTP_HOST = "127.0.0.1" if certificate_case == "wrong_hostname" else "localhost"
    settings.SMTP_PORT = port
    settings.SMTP_USERNAME = "smtp-test-user"
    settings.SMTP_PASSWORD = "smtp-test-only"
    settings.SMTP_FROM_EMAIL = "sender@example.test"
    message = EmailMessage()
    message.set_content("Loopback TLS verification")
    before_data = Mock()

    if certificate_case == "trusted":
        _deliver_via_smtp(message, "recipient@example.test", before_data)
        before_data.assert_called_once_with()
        assert commands == [
            b"EHLO",
            b"STARTTLS",
            b"EHLO",
            b"AUTH",
            b"MAIL",
            b"RCPT",
            b"DATA",
            b"QUIT",
        ]
    else:
        with pytest.raises(ssl.SSLCertVerificationError) as failure:
            _deliver_via_smtp(message, "recipient@example.test", before_data)
        # OpenSSL distinguishes an untrusted self-signed cert from an IP mismatch.
        assert failure.value.verify_code == (18 if certificate_case == "untrusted" else 64)
        before_data.assert_not_called()
        assert commands == [b"EHLO", b"STARTTLS"]
