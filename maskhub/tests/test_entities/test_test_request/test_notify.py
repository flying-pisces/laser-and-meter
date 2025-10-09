import smtplib
from email.headerregistry import Address
from email.parser import Parser
from email.policy import default

import pytest

from maskhub.models import MaskhubUser, TestRequestStatusChange
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.notify import (
    on_submit,
    on_status_change,
    MES_IMPORT_CONTACTS,
    TEST_CONTACTS,
    OPERATIONS_CONTACTS,
)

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


@pytest.fixture(autouse=True)
def mock_send_email(mocker, app_with_emails):
    return mocker.patch("maskhub.core.mail.send_email")


def test_on_submit(mock_send_email, user, wafer_test_request, database):
    status = TestRequestStatus.incoming_wip
    wafer_test_request.status = status.name
    database.session.commit()

    on_submit(wafer_test_request)

    mock_send_email.assert_called_once()
    parsed = parse_message(mock_send_email)

    assert parsed["subject"] == f"TestRequest #{wafer_test_request.id} Submitted"
    assert parsed["to"].addresses == (
        *MES_IMPORT_CONTACTS,
        Address(user.name, addr_spec=user.username),
    )
    assert_html_content(parsed, wafer_test_request)
    assert_change_record(wafer_test_request, status, user)


def test_on_status_change_to_operations(mock_send_email, user, wafer_test_request):
    status = TestRequestStatus.operations_inbox
    test_contact = MaskhubUser(
        name="T&M Engineer",
        username="some_test_engineer@psiquantum.com",
        jwt="dummy",
    )

    wafer_test_request.test_contact = test_contact
    wafer_test_request.status = status.name

    on_status_change(wafer_test_request, user)

    mock_send_email.assert_called_once()
    parsed = parse_message(mock_send_email)

    assert (
        parsed["subject"]
        == f"TestRequest #{wafer_test_request.id} Status: {status.value}"
    )
    assert parsed["to"].addresses == (
        Address(user.name, addr_spec=user.username),
        Address(test_contact.name, addr_spec=test_contact.username),
        *OPERATIONS_CONTACTS,
    )
    assert_html_content(parsed, wafer_test_request)
    assert_change_record(wafer_test_request, status, user)


def test_on_status_change_to_test_queue(mock_send_email, user, wafer_test_request):
    status = TestRequestStatus.test_queue
    test_contact = MaskhubUser(
        name="T&M Engineer",
        username="some_test_engineer@psiquantum.com",
        jwt="dummy",
    )
    operations_contact = MaskhubUser(
        name="Operator",
        username="operator@psiquantum.com",
        jwt="dummy",
    )

    wafer_test_request.test_contact = test_contact
    wafer_test_request.operations_contact = operations_contact
    wafer_test_request.status = status.name

    on_status_change(wafer_test_request, user)

    mock_send_email.assert_called_once()
    parsed = parse_message(mock_send_email)

    assert (
        parsed["subject"]
        == f"TestRequest #{wafer_test_request.id} Status: {status.value}"
    )
    assert parsed["to"].addresses == (
        Address(user.name, addr_spec=user.username),
        Address(test_contact.name, addr_spec=test_contact.username),
        Address(operations_contact.name, addr_spec=operations_contact.username),
    )
    assert_html_content(parsed, wafer_test_request)
    assert_change_record(wafer_test_request, status, user)


def test_on_status_change_to_archive(mock_send_email, user, wafer_test_request):
    status = TestRequestStatus.archived
    wafer_test_request.status = status.name

    on_status_change(wafer_test_request, user)

    mock_send_email.assert_called_once()
    parsed = parse_message(mock_send_email)

    assert (
        parsed["subject"]
        == f"TestRequest #{wafer_test_request.id} Status: {status.value}"
    )
    assert parsed["to"].addresses == (
        Address(user.name, addr_spec=user.username),
        *TEST_CONTACTS,
        *OPERATIONS_CONTACTS,
    )
    assert_html_content(parsed, wafer_test_request)
    assert_change_record(wafer_test_request, status, user)


def assert_change_record(test_request, status, user):
    change_record = TestRequestStatusChange.query.filter(
        TestRequestStatusChange.test_request_id == test_request.id
    ).one()

    assert change_record.status == status.name
    assert change_record.user_id == user.id


def assert_html_content(parsed, wafer_test_request):
    # Test that something is in the template but, not the details
    assert (
        wafer_test_request.name
        in parsed.get_body(preferencelist=("html",)).get_content()
    )


def parse_message(mock_send_email):
    message = mock_send_email.call_args[0][0]
    parser = Parser(policy=default)

    return parser.parsestr(message.as_string())
