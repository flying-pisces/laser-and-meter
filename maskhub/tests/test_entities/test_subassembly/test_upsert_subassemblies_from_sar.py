
from maskhub import models
from maskhub.entities.subassembly_request.frontend import upsert_subassemblies_to_mh


def test_post_subassemblies_to_mh_from_sar(database, subassembly_request):
    assert models.Subassembly.query.count() == 0

    upsert_subassemblies_to_mh(subassembly_request)

    assert models.Subassembly.query.count() == 3
