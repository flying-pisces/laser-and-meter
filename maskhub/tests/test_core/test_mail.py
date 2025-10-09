import smtplib
from email.headerregistry import Address
from email.message import EmailMessage
from email.parser import Parser
from email.policy import default

import pytest

from maskhub.core.mail import send_email, build_email, get_address
from maskhub.models import MaskhubUser

FAKE_SMTP = "not-real-smtp.localhost"


@pytest.fixture
def mock_smtp(mocker):
    return mocker.patch(
        "smtplib.SMTP", return_value=mocker.create_autospec(smtplib.SMTP)
    )


@pytest.fixture
def app_with_emails(app, mock_smtp, mocker):
    mocker.patch.dict(app.config, {"SMTP_SERVER": FAKE_SMTP})
    return app


@pytest.fixture
def email_message():
    message = EmailMessage()
    message["Subject"] = "A pytest email from MaskHub that you should never receive"
    message["From"] = "maskhub_pytest@psiquantum.com"
    message["To"] = "maskhub_pytest_receive@psiquantum.com"
    message.set_content("Some text")
    return message


def test_no_email_if_no_server(mock_smtp, app, email_message):
    send_email(email_message)

    mock_smtp.assert_not_called()


def test_sends_email(mock_smtp, app_with_emails, email_message):
    original_to = email_message["To"]

    send_email(email_message)

    mock_smtp.assert_called_once_with(FAKE_SMTP)
    mock_smtp.return_value.__enter__.return_value.starttls.assert_called_once_with()
    mock_smtp.return_value.__enter__.return_value.send_message.assert_called_once_with(
        email_message
    )
    assert email_message["to"] == original_to


def test_overrides_to_in_test_mode(mock_smtp, app_with_emails, email_message, mocker):
    override_to = "test_override@psiquantum.com"

    mocker.patch.dict(app_with_emails.config, {"TEST_EMAIL": override_to})

    send_email(email_message)

    mock_smtp.assert_called_once_with(FAKE_SMTP)
    mock_smtp.return_value.__enter__.return_value.starttls.assert_called_once_with()
    mock_smtp.return_value.__enter__.return_value.send_message.assert_called_once_with(
        email_message
    )
    assert email_message["to"] == override_to


def test_build_email(mocker, app_with_emails):
    subject = "MaskHub Wants You to Know Something"
    to_addresses = (
        Address("Some User", addr_spec="someuser@psiquantum.com"),
        Address("Some Other User", addr_spec="someotheruser@psiquantum.com"),
    )
    html_template = "test_email.html"
    template_context = {
        "obj": MaskhubUser(),
        "new_status": "Deleted",
    }

    html_content = "<body>My rendered HTML email</body>"
    mock_render = mocker.patch("maskhub.core.mail.render_template")
    mock_render.return_value = html_content

    message = build_email(
        subject,
        to_addresses,
        html_template,
        template_context,
    )
    parsed = Parser(policy=default).parsestr(message.as_string())

    assert parsed["from"].addresses == (
        Address(addr_spec="maskhub-noreply@psiquantum.com"),
    )
    assert parsed["subject"] == subject
    assert parsed["to"].addresses == to_addresses
    assert (
        parsed.get_body(preferencelist=("html",)).get_content() == html_content + "\n"
    )

    mock_render.assert_called_once_with(html_template, **template_context)


def test_get_address(app_with_emails):
    address = Address("Some User", addr_spec="someuser@psiquantum.com")
    user = MaskhubUser(username=address.addr_spec, name=address.display_name)

    assert get_address(user) == address
