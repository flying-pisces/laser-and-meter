from urllib.parse import urlsplit
from maskhub.entities.run.frontend import QUALITY_FLAGS


def test_multiple_quality_flags(aclient, ignored_csrf, run):  # noqa
    form_data = dict(hw_degrading=True, hw_malfunction=True)
    response = aclient.post(f"/run/{run.id}/edit/edit_quality_flags", data=form_data)
    assert response.status_code == 302
    assert run.test_quality_flags == _get_values_from_name_inputs(form_data)
    assert urlsplit(response.location).path == f"/runs/{run.id}"


def test_clear_quality_flag(aclient, ignored_csrf, run):  # noqa
    form_data = dict(hw_degrading=True, hw_malfunction=True)
    aclient.post(f"/run/{run.id}/edit/edit_quality_flags", data=form_data)
    assert run.test_quality_flags == _get_values_from_name_inputs(form_data)
    aclient.post(f"/run/{run.id}/edit/edit_quality_flags", data={})
    assert not run.test_quality_flags


def _get_values_from_name_inputs(form_data):
    keys = list(form_data.keys())
    output = ",".join(v for k, v in QUALITY_FLAGS.items() if k in keys) if keys else None
    return output
