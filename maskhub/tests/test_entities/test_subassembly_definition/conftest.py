import pytest
from maskhub import models


@pytest.fixture
def subdie_dummy(mask_empty):
    subdie = models.Subdie(
        name="Dummy",
        description="this is a dummy subdie description",
        mes_id="B",
        lower_left_x=0,
        lower_left_y=0,
        length_x_um=12000,
        length_y_um=12000,
        arena_part_number="11111112",
        mask_id=mask_empty.id,
    )
    models.db.session.add(subdie)
    models.db.session.commit()
    yield subdie
