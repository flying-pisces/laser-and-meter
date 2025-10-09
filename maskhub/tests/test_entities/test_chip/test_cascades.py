from maskhub.delete import delete_object
from maskhub import models


def test_delete_chip_cascade(aclient, chip):
    assert models.Chip.query.count() == 1
    assert models.Subassembly.query.count() == 1
    assert models.Subdie.query.count() == 1
    assert models.Die.query.count() == 1

    delete_object(models.Chip.query.get(chip.id))

    assert models.Chip.query.count() == 0
    assert models.Subassembly.query.count() == 1
    assert models.Subdie.query.count() == 1
    assert models.Die.query.count() == 1
