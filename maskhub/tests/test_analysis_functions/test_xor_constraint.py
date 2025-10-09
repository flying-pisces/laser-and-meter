import pytest
from maskhub import models
from sqlalchemy.exc import IntegrityError


def test_valid_xor_constraint(aclient):
    analysis_data = {
        "id": 1,
        "output": {"key": "value"},
        "function_name": "test_name",
        "parameters": {"key": "value"},
        "version": "1.0.0",
        "input_hash": "",
        "result_hash": "",
        "summary_plot": "",
        "measurement_id": 1,
    }
    analysis = models.Analysis(**analysis_data)
    _commit_analysis_to_session(analysis)

    assert models.Analysis.query.count() == 1


@pytest.mark.parametrize("analysis_data", [
    pytest.param({
        "id": 1,
        "output": {"key": "value"},
        "function_name": "test_name",
        "parameters": {"key": "value"},
        "version": "1.0.0",
        "input_hash": "",
        "result_hash": "",
        "summary_plot": ""
        }, id="no_foreign_keys"),
    pytest.param({
        "id": 1,
        "output": {"key": "value"},
        "function_name": "test_name",
        "parameters": {"key": "value"},
        "version": "1.0.0",
        "input_hash": "",
        "result_hash": "",
        "summary_plot": "",
        "measurement_id": 1,
        "die_id": 1,
        "wafer_id": 1,
        }, id="more_than_one_foreign_key"),
], ids=lambda data: data[0])
def test_invalid_xor_constaint(aclient, analysis_data):
    analysis = models.Analysis(**analysis_data)

    with pytest.raises(IntegrityError) as excinfo:
        _commit_analysis_to_session(analysis)
        assert "CHECK constraint failed: analysis_ids_xor_constraint" in str(excinfo)


def _commit_analysis_to_session(analysis: models.Analysis):
    models.db.session.add(analysis)
    models.db.session.commit()
