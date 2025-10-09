import pytest
from moto import mock_aws
from moto.core.utils import unix_time_millis

from maskhub.core.aws import get_cloud_logs

GROUP_NAME = "maskhub-test_group"
STREAM_NAME = "maskhub-test-stream"
REQUEST_ID = "123456"


@mock_aws
@pytest.mark.parametrize(
    "group, stream, lookup_id, expected_result",
    [
        (GROUP_NAME, STREAM_NAME, REQUEST_ID, 2),
        (GROUP_NAME, STREAM_NAME, "invalid", None),
        (GROUP_NAME, "invalid", REQUEST_ID, None),
        ("invalid", STREAM_NAME, REQUEST_ID, None),
    ],
)
def test_get_cloud_logs(mocker, logs_client, group, stream, lookup_id, expected_result):
    mocker.patch("flask.current_app.logs_client", logs_client)
    logs_client.create_log_group(logGroupName=GROUP_NAME)
    logs_client.create_log_stream(logGroupName=GROUP_NAME, logStreamName=STREAM_NAME)
    logs_client.put_log_events(
        logGroupName=GROUP_NAME,
        logStreamName=STREAM_NAME,
        logEvents=[
            {
                "timestamp": int(unix_time_millis()),
                "message": f"Request ID: {REQUEST_ID}",
            },
            {"timestamp": int(unix_time_millis()), "message": "Request ID: random"},
            {
                "timestamp": int(unix_time_millis()),
                "message": f"Request ID: {REQUEST_ID}",
            },
        ],
    )

    result = get_cloud_logs(group, stream, lookup_id)

    if expected_result:
        assert len(result) == expected_result
    else:
        assert not result
