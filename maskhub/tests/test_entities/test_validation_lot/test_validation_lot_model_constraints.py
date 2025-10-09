import pytest
from maskhub import models
from sqlalchemy.exc import IntegrityError


def test_unique_validation_lot_name_under_mask(validation_lot):
    assert len(models.ValidationLot.query.all()) == 1
    with pytest.raises(IntegrityError):
        invalid_validation_lot = models.ValidationLot(
            mask_id=validation_lot.mask_id, name=validation_lot.name, wafer_type=validation_lot.wafer_type
        )
        models.db.session.add(invalid_validation_lot)
        models.db.session.commit()
