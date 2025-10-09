import pytest
from sqlalchemy.exc import NoResultFound

from maskhub.models import Mask
from maskhub.entities.test_request.configuration import (
    departments,
    fabs,
    get_supported_tests,
    get_test_request_mask,
)


def sorted_masks(masks):
    return list(sorted(masks, key=lambda m: m.id))


def test_loads_only_relevant_and_valid_masks(
    database,
    mask_with_wafer,
    mask_without_wafer,
    project,
    testsite_with_wafer,
):
    excluded_masks = [
        Mask(
            name="ValidAndNotSelected",
            project_id=project.id,
            testsite_id=testsite_with_wafer.id,
            is_under_active_testing=False,
        ),
        Mask(
            name="SelectedAndInvalid",
            project_id=project.id,
            is_under_active_testing=True,
        ),
    ]

    for mask in excluded_masks:
        database.session.add(mask)

    database.session.commit()

    supported_tests = get_supported_tests()

    assert sorted_masks(supported_tests) == sorted_masks(
        [mask_with_wafer, mask_without_wafer]
    )


def test_finds_the_selected_mask(mask_with_wafer, mask_without_wafer):
    assert get_test_request_mask(mask_without_wafer.id) == mask_without_wafer


def test_fails_if_the_selected_mask_is_invalid(
    database, project, testsite_without_data
):
    mask_without_data = Mask(
        name="NoTestsiteId",
        project_id=project.id,
        testsite_id=testsite_without_data.id,
        is_under_active_testing=True,
    )
    database.session.add(mask_without_data)
    database.session.commit()

    with pytest.raises(RuntimeError):
        get_test_request_mask(mask_without_data.id)


def test_fails_if_the_selected_mask_is_not_available_for_testing(
    database, project, testsite_with_wafer
):
    mask_without_data = Mask(
        name="NotSelected",
        project_id=project.id,
        testsite_id=testsite_with_wafer.id,
        is_under_active_testing=False,
    )
    database.session.add(mask_without_data)
    database.session.commit()

    with pytest.raises(NoResultFound):
        get_test_request_mask(mask_without_data.id)


def test_departments_are_unique():
    assert get_duplicates(departments.values()) == set()


def test_fabs_are_unique():
    assert get_duplicates(fabs.values()) == set()


def get_duplicates(items):
    seen = set()
    duplicates = set()

    for x in items:
        if x in seen:
            duplicates.add(x)
        else:
            seen.add(x)

    return duplicates
