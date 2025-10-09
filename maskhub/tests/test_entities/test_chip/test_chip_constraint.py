from sqlalchemy.exc import IntegrityError
import pytest

from maskhub import models


def test_chip_create_new(aclient, subassembly, subdie, die, chip):
    assert models.Chip.query.count() == 1

    duplicate_chip = models.Chip(
        subassembly_id=subassembly.id, subdie_id=subdie.id, die_id=die.id, status="Active"
    )
    models.db.session.add(duplicate_chip)

    with pytest.raises(IntegrityError) as excinfo:
        models.db.session.commit()
    assert "IntegrityError" in excinfo.value.__str__()
