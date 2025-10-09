from datetime import datetime, timezone
from flask import request, flash
from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.core.associations import associate_dependents_to_reference_model, get_object_ids_to_link
from maskhub.entities.subassembly_test_request.enums import Statuses, Priorities


def make_subassembly_test_request_status_change(subassembly_test_request: models.SubassemblyRequest, status: str):
    status_change = models.SubassemblyTestRequestStatusChange(
        status=status,
        subassembly_test_request_id=subassembly_test_request.id,
        user_id=get_current_user().id
    )
    models.db.session.add(status_change)
    models.db.session.commit()


def create_subassembly_test_request() -> models.SubassemblyTestRequest:
    form = request.form

    need_by_date = _convert_need_by_date_to_datetime(form.get("need_by_date", ""))

    priority = form.get("priority").lower()
    _validate_assigned_priority(priority)

    test_instructions = form.get("test_instructions")
    subassembly_ids_to_test = get_object_ids_to_link(models.Subassembly)
    standard_test_ids_to_test = get_object_ids_to_link(models.SubassemblyDefinitionStandardTest)

    if test_instructions is None and not standard_test_ids_to_test:
        raise _MissingRequiredTestInstructionsOrStandardTest(
            "The test request requires either test instructions or at least 1 standardized test"
        )

    subassembly_test_request = models.SubassemblyTestRequest(
        priority=priority,
        test_objective=form.get("test_objective"),
        test_instructions=test_instructions,
        need_by_date=need_by_date,
        status=Statuses.to_review.value,
        maskhub_user_id=get_current_user().id,
        updated_maskhub_user_id=get_current_user().id
    )
    models.db.session.add(subassembly_test_request)
    models.db.session.flush()

    if len(subassembly_ids_to_test):
        _verify_subassemblies_have_same_definition(subassembly_ids_to_test)

    association_rows = [
        {"dependent_model": models.Subassembly, "dependent_ids": subassembly_ids_to_test},
        {"dependent_model": models.SubassemblyDefinitionStandardTest, "dependent_ids": standard_test_ids_to_test}
    ]
    associate_dependents_to_reference_model(reference=subassembly_test_request, association_rows=association_rows)

    models.db.session.commit()
    return subassembly_test_request


def edit_subassembly_test_request(subassembly_test_request_id: int) -> models.SubassemblyTestRequest:
    subassembly_test_request = models.SubassemblyTestRequest.query.get_or_404(subassembly_test_request_id)
    form = request.form
    message = ""
    priority = form.get("priority").lower()
    _validate_assigned_priority(priority)
    if priority != subassembly_test_request.priority:
        subassembly_test_request.priority = priority
        message += "Priority updated. "
    if form.get("test_objective") != subassembly_test_request.test_objective:
        subassembly_test_request.test_objective = form.get("test_objective")
        message += "Test objective updated. "
    if form.get("test_instructions") != subassembly_test_request.test_instructions:
        subassembly_test_request.test_instructions = form.get("test_instructions")
        message += "Test instructions updated. "

    need_by_date = _convert_need_by_date_to_datetime(form.get("need_by_date", ""))
    if need_by_date != subassembly_test_request.need_by_date:
        subassembly_test_request.need_by_date = need_by_date
        message += "Need by date updated. "

    subassembly_ids_to_test = get_object_ids_to_link(models.Subassembly)
    obj_subassembly_ids = [s.id for s in subassembly_test_request.subassemblies]
    subassembly_is_edited = (sorted(obj_subassembly_ids) != sorted(subassembly_ids_to_test))
    standard_test_ids_to_test = get_object_ids_to_link(models.SubassemblyDefinitionStandardTest)
    obj_standard_test_ids = [st.id for st in subassembly_test_request.standard_tests]
    standard_test_is_edited = (sorted(standard_test_ids_to_test) != sorted(obj_standard_test_ids))

    if subassembly_is_edited:
        _verify_subassemblies_have_same_definition(subassembly_ids_to_test)

    if subassembly_test_request.test_instructions is None and not standard_test_ids_to_test:
        raise _MissingRequiredTestInstructionsOrStandardTest(
            "The test request requires either test instructions or at least 1 standardized test"
        )

    if subassembly_is_edited:
        association_rows = [{"dependent_model": models.Subassembly, "dependent_ids": subassembly_ids_to_test}]
        associate_dependents_to_reference_model(subassembly_test_request, association_rows)
        message += f"Updated associated subassemblies: {subassembly_ids_to_test}. "

    if standard_test_is_edited:
        association_rows = [{"dependent_model": models.SubassemblyDefinitionStandardTest, "dependent_ids": standard_test_ids_to_test}]
        associate_dependents_to_reference_model(reference=subassembly_test_request, association_rows=association_rows)
        message += f"Updated associated standard tests: {standard_test_ids_to_test}. "

    if message != "":
        subassembly_test_request.updated_maskhub_user_id = get_current_user().id
        subassembly_test_request.updated_date = datetime.now(tz=timezone.utc)
        models.db.session.add(subassembly_test_request)
        models.db.session.commit()
        make_subassembly_test_request_status_change(subassembly_test_request, message)
    if request.referrer:
        flash(message, category="info")
        return subassembly_test_request


def _convert_need_by_date_to_datetime(need_by_date: str) -> datetime:
    return datetime.strptime(need_by_date, "%Y-%m-%d") if need_by_date else None


def _validate_assigned_priority(priority: str):
    valid_priorities = {p.value for p in Priorities}  # Use set for faster lookup
    if priority not in valid_priorities:
        raise ValueError(f"Priority must be one of these values: {', '.join(valid_priorities)}.")


def _verify_subassemblies_have_same_definition(subassembly_ids: list[int]) -> None:
    subassembly_definition_ids = (
        models.Subassembly.query
        .join(models.SubassemblyRequest)
        .join(models.SubassemblyDefinition)
        .filter(models.Subassembly.id.in_(subassembly_ids))
        .with_entities(models.SubassemblyDefinition.id)
        .distinct()
    )
    unique_definition_ids = {row[0] for row in subassembly_definition_ids}

    if len(unique_definition_ids) > 1:
        raise _DifferentSubassemblyDefinitionError(
            "Subassemblies chosen for the test request must be made from the same subassembly definition."
        )

    return unique_definition_ids.pop()


class _MissingRequiredTestInstructionsOrStandardTest(Exception):
    pass


class _DifferentSubassemblyDefinitionError(Exception):
    pass


class _DifferentStandardTestDefinitionError(Exception):
    pass


class _DifferentStandardTestAndSubassemblyDefinitionError(Exception):
    pass
