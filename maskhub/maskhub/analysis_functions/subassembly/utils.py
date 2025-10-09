

from maskhub import models


def assert_measurements_of_correct_subassembly(subassembly_id: int, measurement_ids: list[int]):
    query = (
        models.Measurement.query.with_entities(
            models.Measurement.subassembly_id,
        ).filter(models.Measurement.id.in_(measurement_ids))  # type: ignore
    )
    subassembly_ids = set(r.subassembly_id for r in query.all())
    assert len(subassembly_ids) == 1, "At least two measurements are of different subasssemblies"
    assert list(subassembly_ids)[0] == subassembly_id, "At least one measurement is of the wrong subassembly"
