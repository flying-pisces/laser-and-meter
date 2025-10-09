import smtplib
import pytest
from email.headerregistry import Address
from email.parser import Parser
from email.policy import default
from flask import url_for

FAKE_SMTP = "not-real-smtp.localhost"


@pytest.fixture
def mock_smtp(mocker):
    return mocker.patch("smtplib.SMTP", return_value=mocker.create_autospec(smtplib.SMTP))


@pytest.fixture
def app_with_emails(app, mock_smtp, mocker):
    mocker.patch.dict(app.config, {"SMTP_SERVER": FAKE_SMTP})
    return app


@pytest.fixture()
def mock_send_email(mocker, app_with_emails):
    return mocker.patch("maskhub.entities.wafer_receive_request.frontend.send_email")


def test_complete_wafer_receive_request(mock_send_email, aclient, wafer_receive_request):
    assert wafer_receive_request.received_date is None
    assert wafer_receive_request.receiver_id is None

    response = aclient.post(url_for("frontend.wafer_receive_request_complete", wafer_receive_request_id=wafer_receive_request.id))
    assert response.status_code == 302

    assert wafer_receive_request.received_date == wafer_receive_request.updated_date
    assert wafer_receive_request.receiver_id == wafer_receive_request.updated_maskhub_user_id

    mock_send_email.assert_called_once()
    parsed = parse_message(mock_send_email)
    assert parsed["subject"] == "Wafer Receive Request Completed – Action Required"
    assert parsed["to"].addresses == (
        Address("", addr_spec="photonics-all@psiquantum.com"),
        Address("", addr_spec="foundryengineering@psiquantum.com"),
        Address("", addr_spec="testuser@psiquantum.com"),
        Address("", addr_spec="ebasora@psiquantum.com"),
    )


def parse_message(mock_send_email):
    message = mock_send_email.call_args[0][0]
    parser = Parser(policy=default)

    return parser.parsestr(message.as_string())
