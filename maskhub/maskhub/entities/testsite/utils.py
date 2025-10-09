from maskhub import models


def get_testsite_for_wafer(wafer):
    """If wafers or lots had a testsite_id, this could be way more sensible"""
    return (
        models.Testsite.query.join(models.Mask)
        .join(models.Mask.cells)
        .join(models.Cell.devices)
        .join(models.Device.measurements)
        .join(models.Measurement.dies)
        .filter(models.Die.wafer_id == wafer.id)
        .first()
    )


def wafermap_to_coordinates(testsite) -> list[tuple[int, int]]:
    """Extracts coordinates from the testsite"""
    return _get_coordinates_from_wafer_dies(testsite.wafer_dies)


def _get_coordinates_from_wafer_dies(
    testsite_wafer_dies: list[dict]
) -> list[tuple[int, int]]:
    """New method. Needed for test requests and more intuitive."""
    return [(die.get("x"), die.get("y")) for die in testsite_wafer_dies]
