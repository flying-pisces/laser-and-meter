"""
This module contains functions for maskhub to send emails by accessing an SMTP server.
"""
import smtplib
from email.headerregistry import Address
from email.message import EmailMessage
from typing import Any, Iterable

from flask import current_app, render_template

from maskhub.models import MaskhubUser

FROM = "maskhub-noreply@psiquantum.com"


def send_email(message: EmailMessage):
    smtp_server = current_app.config.get("SMTP_SERVER", None)

    if not smtp_server:
        current_app.logger.info("No SMTP Server is configured.")
        return

    _set_to_override(message)
    _do_send(message, smtp_server)


def build_email(
    subject: str,
    to_addresses: Iterable[Address],
    html_template: str,
    template_context: dict[Any, Any],
) -> EmailMessage:
    smtp_server = current_app.config.get("SMTP_SERVER")

    if not smtp_server:
        current_app.logger.info("No SMTP Server is configured.")
        return

    message = EmailMessage()
    message["From"] = FROM
    message["Subject"] = subject
    message["To"] = to_addresses
    message.set_content(
        render_template(html_template, **template_context), subtype="html"
    )

    return message


def get_address(user: MaskhubUser) -> Address:
    smtp_server = current_app.config.get("SMTP_SERVER")

    if not smtp_server:
        current_app.logger.info("No SMTP Server is configured.")
        return

    return Address(user.name, addr_spec=user.username)


def _set_to_override(message):
    test_email = current_app.config.get("TEST_EMAIL", None)

    if test_email:
        current_app.logger.info(
            f'Sending email only to {test_email=} instead of the original {message["to"]=}'
        )
        del message["to"]
        message["to"] = test_email


def _do_send(message, smtp_server):
    with smtplib.SMTP(smtp_server) as client:
        client.starttls()
        current_app.logger.info(f'Sending email via {smtp_server=} to {message["to"]}')
        client.send_message(message)
