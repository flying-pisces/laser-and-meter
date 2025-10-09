import io
import pytest
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.wrapper import validate_and_commit_analysis
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError


@pytest.fixture()
def first_reference_analysis(wafer):
    analysis_result = _get_analysis_result(wafer)
    return validate_and_commit_analysis(analysis_result)


@pytest.fixture()
def second_reference_analysis(wafer):
    analysis_result = _get_analysis_result(wafer)
    return validate_and_commit_analysis(analysis_result)


@pytest.fixture()
def dependent_analysis_with_two_references(wafer, first_reference_analysis, second_reference_analysis):
    analysis_result = _get_analysis_result(wafer, [first_reference_analysis.id, second_reference_analysis.id])
    return validate_and_commit_analysis(analysis_result)


@pytest.fixture()
def dependent_analysis_with_one_reference(wafer, second_reference_analysis):
    analysis_result = _get_analysis_result(wafer, [second_reference_analysis.id])
    return validate_and_commit_analysis(analysis_result)


def test_reference_dependent_relationship_transversal(dependent_analysis_with_two_references, dependent_analysis_with_one_reference):
    assert len(dependent_analysis_with_one_reference.reference_analyses) == 1
    reference_of_one_dependent = dependent_analysis_with_one_reference.reference_analyses[0]
    assert len(reference_of_one_dependent.dependent_analyses) == 2
    derived_dependent_analysis_with_two_references = [
        a for a in reference_of_one_dependent.dependent_analyses if a != dependent_analysis_with_one_reference
    ][0]

    assert len(derived_dependent_analysis_with_two_references.reference_analyses) == 2
    assert reference_of_one_dependent in derived_dependent_analysis_with_two_references.reference_analyses


def test_deleting_references_does_not_delete_dependent_analyses(dependent_analysis_with_two_references):
    assert models.Analysis.query.count() == 3
    reference_analyses = dependent_analysis_with_two_references.reference_analyses
    for pa in reference_analyses:
        models.db.session.delete(pa)
    models.db.session.commit()
    assert models.Analysis.query.count() == 1
    assert models.Analysis.query.first() == dependent_analysis_with_two_references
    assert len(dependent_analysis_with_two_references.reference_analyses) == 0


def test_check_constraint_reference_and_dependent_analyses_must_be_different(first_reference_analysis):
    query = insert(models.analysis_analysis_association).values(
        {"reference_analysis_id": first_reference_analysis.id, "dependent_analysis_id": first_reference_analysis.id}
    )
    with pytest.raises(IntegrityError) as error:
        models.db.session.execute(query)
    assert "CHECK constraint failed: cannot_self_associate_analyses" in str(error.value.orig)


def test_unique_constraint_per_analysis_association_record(second_reference_analysis, dependent_analysis_with_one_reference):
    query = insert(models.analysis_analysis_association).values(
        {"reference_analysis_id": second_reference_analysis.id, "dependent_analysis_id": dependent_analysis_with_one_reference.id}
    )
    with pytest.raises(IntegrityError) as error:
        models.db.session.execute(query)
    assert "UNIQUE constraint failed" in str(error.value.orig)


def _get_analysis_result(wafer: models.Wafer, analysis_ids: list = []):
    return AnalysisFunctionOutput(
        wafer_id=wafer.id, output={"dummy_key": "dummy_value"}, meta={"analysis_ids": analysis_ids}, summary_plot=io.BytesIO(b"")
    )
