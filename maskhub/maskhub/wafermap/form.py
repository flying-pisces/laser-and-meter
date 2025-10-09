from flask_wtf import FlaskForm
from wtforms import SelectField, BooleanField, SubmitField, DecimalField
from maskhub import models
from flask import request
from maskhub.wafermap.colormaps import COLORMAPS
from maskhub.wafermap.queries import analysis_query


VIEW_MODES = [
    ["measurement", "Measurements"],
    ["analysis_plot", "Analysis plots"],
    ["analysis_value", "Analysis values"],
]

ANALYSIS_LEVELS = [
    ["die", "Die-level"],
    ["measurement", "Measurement-level"],
]

OPERATORS = [
    ["", "don't threshold"],
    ["gt", "greater than"],
    ["lt", "less than"],
]


class WafermapForm(FlaskForm):
    """Form for configuring a wafermap"""

    device = SelectField("Device", coerce=int)
    device_group = SelectField("Device group", coerce=int)
    run = SelectField("Run", coerce=int)
    mode = SelectField("Display", coerce=str, choices=VIEW_MODES, default="measurement")
    analysis_level = SelectField(
        "Analysis level", coerce=str, choices=ANALYSIS_LEVELS, default="die"
    )
    measurement_type = SelectField("Measurement type", coerce=str)
    analysis_function = SelectField("Analysis function", coerce=str)
    analysis_key = SelectField("Analysis key", coerce=str)
    analysis_extra_value_key = SelectField("Auxiliary/threshold key", coerce=str)
    choices = [(-1, "All")] + [(i, i) for i in range(10)]
    analysis_list_index = SelectField("Output list index", coerce=int, choices=choices)
    analysis_is_latest = BooleanField("Only show latest results", default=True)
    ignore_threshold = DecimalField("Threshold value", default=0.9)
    ignore_operator = SelectField("Threshold behavior", choices=OPERATORS)
    colormap = SelectField("Colormap", choices=COLORMAPS, default=COLORMAPS[0])
    submit = SubmitField("Update")


def _apply_default(field, form):
    """TODO: There is probably a native way to do this in wtforms"""
    if not field.data and field.choices:
        field.data = field.choices[0][0]
    if not field.choices:
        field.data = -1
        field.render_kw = dict(disabled="disabled")
        form.prediction = False


def get_form(wafer):
    """Creates the wafermap view form and populates dropdowns"""
    form = WafermapForm(request.args)
    form.prediction = True

    # Make form data objecty for easier access
    options = type("options", (object,), form.data)

    form.run.choices = _get_run_choices(wafer.id, options)
    _apply_default(form.run, form)

    form.device_group.choices = _get_device_group_choices(wafer.id, options)
    _apply_default(form.device_group, form)

    form.device.choices = _get_device_choices(wafer.id, options)
    _apply_default(form.device, form)

    form.measurement_type.choices = _get_measurement_type_choices(wafer.id, options)
    _apply_default(form.measurement_type, form)

    if form.mode.data in ("analysis_value", "analysis_plot"):
        form.analysis_function.choices = _get_analysis_function_choices(
            wafer.id, options
        )
        _apply_default(form.analysis_function, form)

    if form.mode.data == "analysis_value":
        form.analysis_key.choices = _get_analysis_key_choices(wafer.id, options)
        form.analysis_extra_value_key.choices = [
            ("N/A", "N/A")
        ] + form.analysis_key.choices
        _apply_default(form.analysis_key, form)
        _apply_default(form.analysis_extra_value_key, form)

    return form


def _get_run_choices(wafer_id: int, form) -> list[tuple]:
    """Get runs which are relevant for a given wafer"""
    query = models.db.session.query(models.Run.name, models.Run.id, models.Run.timestamp)
    query = query.join(models.Measurement).join(models.Die).join(models.Wafer)
    query = query.filter(models.Wafer.id == wafer_id)
    query = query.order_by(models.Run.timestamp.desc())
    query = query.distinct()
    output = [(run.id, f"{run.name} (#{run.id})") for run in query.all()]
    output = [(-1, "Any")] + output
    return output


def _get_measurement_type_choices(wafer_id: int, form) -> list[tuple]:
    """Get allowed measurement types"""
    query = models.db.session.query(models.Measurement.type)
    query = query.join(models.Die).join(models.Wafer)
    query = query.filter(models.Wafer.id == wafer_id)
    if form.run and form.run != -1:
        query = query.filter(models.Measurement.run_id == form.run)
    if form.device:
        query = query.join(models.Device)
        query = query.filter(models.Device.id == form.device)
    query = query.order_by(models.Measurement.type)
    query = query.distinct()
    output = [
        (measurement_type, measurement_type) for (measurement_type,) in query.all()
    ]
    if (
        form.mode in {"analysis_plot", "analysis_value"}
        and form.analysis_level == "die"
    ):
        output = [("any", "Any")] + output
    return output


def _get_device_group_choices(wafer_id: int, form) -> list[tuple]:
    """Get options for the device group list"""
    query = models.db.session.query(models.DeviceGroup.name, models.DeviceGroup.id)
    query = query.join(models.DeviceGroup.devices)
    query = query.join(models.Measurement).join(models.Cell)
    query = query.join(models.Die).join(models.Wafer)
    query = query.filter(models.Wafer.id == wafer_id)
    if form.run and form.run != -1:
        query = query.filter(models.Measurement.run_id == form.run)
    query = query.order_by(models.DeviceGroup.name)
    query = query.distinct()
    return [
        (device_group_id, f"{name} (#{device_group_id})")
        for name, device_group_id in query.all()
    ]


def _get_device_choices(wafer_id, form):
    """Get options for the device list"""
    query = models.db.session.query(models.Cell.name, models.Device.id)
    query = query.join(models.Measurement).join(models.Cell)
    query = query.join(models.Die).join(models.Wafer)
    query = query.filter(models.Wafer.id == wafer_id)
    if form.device_group:
        query = query.join(models.Device.device_groups)
        query = query.filter(models.DeviceGroup.id == form.device_group)
    if form.run and form.run != -1:
        query = query.filter(models.Measurement.run_id == form.run)
    query = query.order_by(models.Cell.name)
    query = query.distinct()
    output = [(device_id, f"{name} (#{device_id})") for name, device_id in query.all()]
    if (
        form.mode in {"analysis_plot", "analysis_value"}
        and form.analysis_level == "die"
    ):
        output = [(-1, "Any")] + output
    return output


def _get_flattened_keys(d, prefix=""):
    """Recurse over a dictionary to get keys with float values"""
    for k, v in d.items():
        new_prefix = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            for key in _get_flattened_keys(v, prefix=new_prefix):
                yield key
        # TODO: support textual values and lists (needs a lot of styling changes)
        elif isinstance(v, float):
            yield new_prefix
        else:
            continue


def _get_analysis_function_choices(wafer_id, form):
    """Get options for the function list. TODO: duplicate work"""
    query = analysis_query(wafer_id, form, cols=[models.Analysis.function_name])
    query = query.limit(1000)
    return [(k, k) for k in sorted(set(k for (k,) in query.all()))]


def _get_analysis_key_choices(wafer_id, form):
    """Get options for the analysis key list. TODO: duplicate work"""
    query = analysis_query(wafer_id, form, cols=[models.Analysis.output])
    query = query.limit(1000)
    keys = set(k for (o,) in query.all() for k in _get_flattened_keys(o))
    return [(k, k) for k in sorted(keys)]
