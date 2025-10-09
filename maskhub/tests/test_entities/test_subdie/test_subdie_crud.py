from flask import url_for
import pytest

from maskhub import models


@pytest.fixture
def subdie_data():
    return dict(
        name="subdie",
        description="this is a subdie",
        mes_id="A",
        lower_left_x=0,
        lower_left_y=0,
        length_x_um=12000,
        length_y_um=12000,
        arena_part_number="11111111",
    )


@pytest.fixture
def updated_subdie_data():
    return dict(
        name="subdie_updated",
        description="this is a new subdie description",
        mes_id="B",
        lower_left_x=1,
        lower_left_y=1,
        length_x_um=6000,
        length_y_um=6000,
        arena_part_number="11111110",
    )


def test_subdie_crud(aclient, subdie_data, updated_subdie_data, mask_empty):
    assert models.Subdie.query.count() == 0
    response = aclient.post(
        url_for("frontend.mask_add_subdie", mask_id=mask_empty.id),
        data=subdie_data,
    )

    assert response.status_code == 302
    assert models.Subdie.query.count() == 1

    subdie = models.Subdie.query.first()
    response = aclient.post(
        url_for(
            "frontend.mask_update_subdie", mask_id=mask_empty.id, subdie_id=subdie.id
        ),
        data=updated_subdie_data,
    )

    subdie = models.Subdie.query.first()
    assert response.status_code == 302

    for key in updated_subdie_data.keys():
        assert getattr(subdie, key) == updated_subdie_data[key]

    response = aclient.post(
        url_for(
            "frontend.mask_delete_subdie", mask_id=mask_empty.id, subdie_id=subdie.id
        )
    )

    assert models.Subdie.query.count() == 0
