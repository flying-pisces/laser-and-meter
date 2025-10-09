import pytest
from flask import url_for


def test_invalid_mask_devices(aclient):
    response = aclient.get(
        url_for("apiv2.mask_devices", id=9999),
        json=dict(device_group_name="ALL"),
    )

    assert response.status_code == 404
    assert "Could not find the mask" in response.json["message"]


@pytest.mark.parametrize(
    "device_group_name, count",
    [
        pytest.param("Tapers", 4, id="valid_mask_with_device_group"),
        pytest.param(
            "DUMMYGROUPNAME",
            0,
            id="non_existent_device_group",
        ),
        pytest.param(
            "",
            57,
            id="no_device_group",
        ),
    ],
    ids=lambda data: data[0],
)
def test_valid_mask_devices(aclient, mask, device_group_name, count):
    response = aclient.get(
        url_for("apiv2.mask_devices", id=mask.id),
        json=dict(device_group_name=device_group_name),
    )
    assert response.status_code == 200
    result = response.json
    assert isinstance(result, list)
    assert len(result) == count
    if result:
        device_group = result[0]
        for key in [
            "id",
            "cell_id",
            "x",
            "y",
            "bbox",
            "cell_name",
            "cell_description",
            "device_groups",
            "cell_meta",
        ]:
            assert key in device_group.keys()
