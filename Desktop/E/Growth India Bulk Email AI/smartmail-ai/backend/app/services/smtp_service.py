"""SMTP handshake, TLS negotiation, and authentication verification (never sends emails)."""

import smtplib
import socket
import ssl

from app.models.enums import SmtpEncryptionType


class SmtpConnectionError(Exception):
    """Structured non-sensitive SMTP connection or authentication error."""

    def __init__(self, message: str, *, error_code: str) -> None:
        super().__init__(message)
        self.error_code = error_code


def test_smtp_connection(
    *,
    host: str,
    port: int,
    username: str,
    password: str,
    encryption: SmtpEncryptionType,
    timeout: float = 10.0,
) -> None:
    """Verify SMTP connectivity, TLS negotiation, and login without sending any email."""
    tls_context = ssl.create_default_context()
    server: smtplib.SMTP | None = None

    try:
        if encryption == SmtpEncryptionType.SSL_TLS:
            server = smtplib.SMTP_SSL(
                host=host,
                port=port,
                timeout=timeout,
                context=tls_context,
            )
            server.ehlo()
        else:
            server = smtplib.SMTP(host=host, port=port, timeout=timeout)
            server.ehlo()
            server.starttls(context=tls_context)
            server.ehlo()

        server.login(username, password)
    except smtplib.SMTPAuthenticationError as exc:
        raise SmtpConnectionError(
            "SMTP authentication failed. Check your username and password or app password.",
            error_code="smtp_auth_failed",
        ) from exc
    except (TimeoutError, socket.timeout) as exc:
        raise SmtpConnectionError(
            "Connection to the SMTP server timed out. Verify the host and port.",
            error_code="smtp_timeout",
        ) from exc
    except socket.gaierror as exc:
        raise SmtpConnectionError(
            "Could not resolve the SMTP hostname. Check the server address.",
            error_code="smtp_host_unreachable",
        ) from exc
    except ssl.SSLError as exc:
        raise SmtpConnectionError(
            "TLS/SSL negotiation failed. Check that the port matches the selected encryption type.",
            error_code="smtp_tls_failed",
        ) from exc
    except smtplib.SMTPException as exc:
        raise SmtpConnectionError(
            "SMTP server rejected the connection or handshake.",
            error_code="smtp_protocol_error",
        ) from exc
    except OSError as exc:
        raise SmtpConnectionError(
            "Unable to connect to the SMTP server. Verify host, port, and firewall rules.",
            error_code="smtp_network_error",
        ) from exc
    finally:
        if server is not None:
            try:
                server.quit()
            except Exception:
                try:
                    server.close()
                except Exception:
                    pass
