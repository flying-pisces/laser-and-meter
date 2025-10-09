import collections
import datetime
import json

from maskhub import models
from maskhub.entities.metrology_request.types import MaterialSizes, ProcessTypes


class EndpointValidationError(Exception):
    pass


def _get_project(form_project_id):
    try:
        project_id = int(form_project_id)
        return models.Project.query.get(project_id)
    except (ValueError, TypeError):
        return None


def _is_status_code_error(status_code):
    return status_code is not None and status_code not in models.MetrologyTestStatusCode.values()


class AttrJson:
    """ Custom validation for API-based endpoint with MetrologyRequest+ form data

    wtforms.Form (the base class of many forms) expects to be able to access attributes
    using getattr, which dict() doesn't support. For most fields this isn't a
    problem, but in this particular use case /nested/ fields aren't populating directly
    with the form instantiation. To get around this limitation in wtforms.Form, this
    class updates its `__dict__` object with a `kwargs` dictionary so that
    getattr(GetAttrDict, <your_kwargs_key>) works

    Note:
        This method of validating is attributed to
        https://stackoverflow.com/questions/32062097/using-flask-wtforms-validators-without-using-a-form/32063210#32063210
    """
    def __init__(self, **kwargs):
        """Initialize class with attributes for every dictionary key

        Args:
            **kwargs: dictionary from API's JSON
        """
        self.__dict__.update(kwargs)
        self.errors = []

    def compute_validation_errors(self):
        """Computes errors that occur when validating form

        Returns:
            List of errors, where each error is a single string. An empty list corresponds to no errors
        """
        self._validate_expected_dict_keys()
        self._validate_request_name()
        self._validate_wafer_ids()
        self._validate_chip_ids()
        self._validate_priority()
        self._validate_process_type()
        self._validate_material_size()
        self._validate_project_id()
        self._validate_requested_completion_date()
        self._validate_status_code()
        self._validate_steps()

        return self.errors

    def _validate_expected_dict_keys(self):
        required_keys = (
            "request_name",
            "wafer_ids",
            "chip_ids",
            "priority",
            "process_type",
            "material_size",
            "project_id",
            "program",
            "requested_completion_date",
            "status_code",
            "steps",
        )
        for key in required_keys:
            if key not in self.__dict__:
                self.errors.append(f"Error: expected key {key}")

    def _validate_request_name(self):
        request_name = getattr(self, "request_name", None)
        if request_name is None:
            return

        if not len(request_name):
            self.errors.append("request_name cannot be empty")

    def _validate_wafer_ids(self):
        wafer_ids = getattr(self, "wafer_ids", None)
        if wafer_ids is None:
            return

        if not len(wafer_ids):
            self.errors.append("wafer_ids cannot be empty")
            return

        wafer_id_list = wafer_ids.split(',')
        for wafer_id in wafer_id_list:
            if len(wafer_id.strip()) not in (10, 12):
                self.errors.append(f"wafer_id='{wafer_id.strip()}' must be 10 or 12 characters")

        _raise_error_on_duplicate([
            wafer_id.strip()
            for wafer_id in wafer_id_list
        ])

    def _validate_chip_ids(self):
        chip_ids = getattr(self, "chip_ids", None)
        if chip_ids is None:
            return
        if not len(chip_ids):
            return

        chip_ids_list = chip_ids.split(',')
        for chip_id in chip_ids_list:
            try:
                _ = int(chip_id)
            except ValueError:
                self.errors.append(f"chip_id='{chip_id.strip()}' is not castable to an int")

        _raise_error_on_duplicate([
            chip_id.strip()
            for chip_id in chip_ids_list
        ])

    def _validate_priority(self):
        priority = getattr(self, "priority", None)
        if priority is None:
            return

        try:
            priority_int = int(priority)
            if not (0 <= priority_int <= 2):
                self.errors.append("priority must be 0 (high), 1 (med), or 2 (low)")
        except ValueError:
            self.errors.append("priority must be 0 (high), 1 (med), or 2 (low)")

    def _validate_process_type(self):
        process_type = getattr(self, "process_type", None)
        if process_type is None:
            return

        if process_type not in ProcessTypes.values():
            self.errors.append(f"process_type must be one of the following: {', '.join(ProcessTypes.values())}")

    def _validate_material_size(self):
        material_size = getattr(self, "material_size", None)
        if material_size is not None and material_size not in MaterialSizes.valid_sizes():
            self.errors.append(f"material_size must be one of the following: {', '.join(MaterialSizes.valid_sizes())}")

    def _validate_project_id(self):
        project_id = getattr(self, "project_id", None)
        if project_id is None:
            return

        if len(project_id.strip()):
            try:
                project = _get_project(project_id)
                if project is None:
                    self.errors.append(f"Invalid project_id: {project}")
            except Exception as e:
                self.errors.append(f"{project_id=} is not castable to an int. {e}")

    def _validate_requested_completion_date(self):
        requested_completion_date = getattr(self, "requested_completion_date", None)
        if requested_completion_date is None:
            return
        if len(requested_completion_date) == 0:
            return

        try:
            _ = datetime.datetime.fromisoformat(requested_completion_date)
        except ValueError:
            self.errors.append(
                "requested_completion_date must be empty (no completion date) or in the format YYYY-MM-DD"
            )

    def _validate_status_code(self):
        status_code = getattr(self, "status_code", None)
        if _is_status_code_error(status_code):
            self.errors.append(
                f"{status_code=} must be one of the following: {', '.join(models.MetrologyTestStatusCode.values())}"
            )

    def _validate_steps(self):
        steps = getattr(self, "steps", None)
        if steps is None:
            return

        step_required_keys = set({
            "station_name",
            "recipe",
            "instruction",
            "filenames",
            "json",
        })
        metrology_stations = _get_metrology_stations()
        for idx, step in enumerate(steps):
            unusable_keys = set(step.keys()).difference(step_required_keys)
            if len(unusable_keys):
                self.errors.append(f"Step {idx} cannot use the following keys: {', '.join(unusable_keys)}")

            if step.get("station_name") not in metrology_stations:
                self.errors.append(f"Step {idx}'s station {step['station_name']} is invalid")

            for json_timestamp in ["move_in", "start", "stop", "move_out"]:
                str_json = step.get(json_timestamp)
                if str_json is not None:
                    try:
                        _ = datetime.datetime.fromisoformat(str_json)
                    except ValueError:
                        self.errors.append(f"Step {idx}'s {json_timestamp} must be in ISO-8601 format")

            status_code = step.get("status_code", None)
            if _is_status_code_error(status_code):
                self.errors.append(
                    f"Step {idx}'s {status_code=} must be one of the following: "
                    f"{', '.join(models.MetrologyTestStatusCode.values())}"
                )

            try:
                json.loads(step['json'])
            except Exception:
                self.errors.append(f"Step {idx}'s JSON {step['json']} is invalid")


def _raise_error_on_duplicate(list_):
    if not len(list_):
        return

    if hasattr(list_[0], 'value'):
        list_ = [
            item.value
            for item in list_
        ]

    if len(list_) != len(set(list_)):
        duplicates = [
            str(item)
            for item, count in collections.Counter(list_).items()
            if count > 1
        ]
        raise EndpointValidationError(f"Duplicate item(s) detected: {', '.join(duplicates)}")


def _get_metrology_stations():
    metrology_stations = list(
        zip(
            *models.MetrologyStation.query
            .with_entities(models.MetrologyStation.name)
            .all()
        )
    )
    return metrology_stations[0] if len(metrology_stations) else []
