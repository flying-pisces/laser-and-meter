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
    return mocker.patch("maskhub.core.mail.send_email")


def test_post_heartbeat_with_run_name_not_matching_run(aclient, run, teststation):
    post_data = dict(
        code=0,
        status="STARTED",
        version="1.8.20",
        run_name=run.name + "-other",
        teststation_id=teststation.id,
    )
    response = aclient.post(url_for("apiv2.heartbeats"), data=post_data)
    assert response.status_code == 200
    assert response.json["code"] == post_data["code"]
    assert response.json["status"] == post_data["status"]
    assert response.json["version"] == post_data["version"]
    assert response.json["run_name"] is None
    assert response.json["teststation"] == post_data["teststation_id"]
    assert response.json["run"] is None


def test_post_heartbeat_with_run_name_matching_run(aclient, run, teststation):
    post_data = dict(
        code=0,
        status="RUNNING",
        version="1.8.20",
        run_name=run.name,
        teststation_id=teststation.id,
    )
    response = aclient.post(url_for("apiv2.heartbeats"), data=post_data)
    assert response.status_code == 200
    assert response.json["code"] == post_data["code"]
    assert response.json["status"] == post_data["status"]
    assert response.json["version"] == post_data["version"]
    assert response.json["run_name"] == post_data["run_name"]
    assert response.json["teststation"] == post_data["teststation_id"]
    assert response.json["run"] == run.id


def test_post_failing_heartbeat_with_run_name_matching_run(
    aclient,
    run,
    teststation,
    mock_send_email,
):
    post_data = dict(
        code=-1,
        status="FAILED",
        exception="Dummy Exception from Test SW to MaskHub",
        version="1.8.20",
        run_name=run.name,
        teststation_id=teststation.id,
    )

    response = aclient.post(url_for("apiv2.heartbeats"), data=post_data)
    assert response.status_code == 200
    assert response.json["code"] == post_data["code"]
    assert response.json["status"] == post_data["status"]
    assert response.json["version"] == post_data["version"]
    assert response.json["run_name"] == post_data["run_name"]
    assert response.json["exception"] == post_data["exception"]
    assert response.json["teststation"] == post_data["teststation_id"]
    assert response.json["run"] == run.id
    mock_send_email.assert_called_once()
    parsed = parse_message(mock_send_email)
    assert parsed["subject"] == f"MaskHub received an exception for test station : {teststation.name}"
    assert parsed["to"].addresses == (Address("", addr_spec="opuranik@psiquantum.com"),)


def parse_message(mock_send_email):
    message = mock_send_email.call_args[0][0]
    parser = Parser(policy=default)

    return parser.parsestr(message.as_string())


def test_post_heartbeat_with_wafer_and_die_ids(aclient, run, teststation, wafer, die):
    post_data = dict(
        code=0,
        status="STARTED",
        version="1.8.20",
        run_name=run.name + "-other",
        teststation_id=teststation.id,
        wafer_id=wafer.id,
        die_id=die.id,
    )
    response = aclient.post(url_for("apiv2.heartbeats"), data=post_data)
    assert response.status_code == 200
    assert response.json["code"] == post_data["code"]
    assert response.json["status"] == post_data["status"]
    assert response.json["version"] == post_data["version"]
    assert response.json["run_name"] is None
    assert response.json["teststation"] == post_data["teststation_id"]
    assert response.json["run"] is None
    assert response.json["wafer"] == post_data["wafer_id"]
    assert response.json["die"] == post_data["die_id"]
