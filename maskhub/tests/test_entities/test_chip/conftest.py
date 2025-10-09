import pytest
import json

from maskhub import models


@pytest.fixture()
def second_die(wafer):
    """Post a second die on the wafer"""
    x, y = 1, 1
    meta = (json.dumps({"die details": {"name": "die2", "type": "edge"}}),)
    args = dict(name=f"Die_{x}_{y}", x=x, y=y, wafer_id=wafer.id, meta=meta)
    die = models.Die(**args)
    models.db.session.add(die)
    models.db.session.commit()
    yield die


@pytest.fixture()
def third_die(wafer):
    """Post a third die on the wafer"""
    x, y = 1, 0
    meta = (json.dumps({"die details": {"name": "die3", "type": "edge"}}),)
    args = dict(name=f"Die_{x}_{y}", x=x, y=y, wafer_id=wafer.id, meta=meta)
    die = models.Die(**args)
    models.db.session.add(die)
    models.db.session.commit()
    yield die


@pytest.fixture()
def second_subdie(mask_empty_no_testsite):
    subdie = models.Subdie(
        name="Second Subdie Name",
        description="this is a second subdie description",
        mes_id="B",
        lower_left_x=0,
        lower_left_y=2,
        length_x_um=12000,
        length_y_um=12000,
        arena_part_number="11111111",
        mask_id=mask_empty_no_testsite.id,
    )
    models.db.session.add(subdie)
    models.db.session.commit()
    yield subdie


@pytest.fixture
def second_chip(die, subdie):
    chip = models.Chip(
        name=f"{die.wafer.name}.{die.x}.{die.y}.{subdie.mes_id}",
        description="This is a second chip description",
        subassembly_id=None,
        die_id=die.id,
        subdie_id=subdie.id,
        status="Active",
    )
    models.db.session.add(chip)
    models.db.session.commit()
    yield chip
