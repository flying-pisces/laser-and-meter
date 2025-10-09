
from flask import url_for


def test_metrologystep_mark_as_bad(app, metrology_step):
    with app.test_client() as client:
        _ = client.post(
            url_for('frontend.mark_material_as_bad', step_id=metrology_step.id)
        )

    assert metrology_step.metrology_request.is_bad
