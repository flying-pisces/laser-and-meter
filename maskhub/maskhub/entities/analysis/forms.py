from flask_wtf import FlaskForm
from maskhub import models
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub.analysis_functions.measurement import (
    snspd_iv,
    pnrd_iv,
    analyze_snspd_pcr,
    analyze_Tc,
    detector_timetraces,
    detectors_resistor_iv,
    detector_pcr,
    detector_histograms,
    pnrd_noise_threshold,
)
from maskhub.analysis_functions.die import (
    detectors_electrical_iv_rsq_da2,
    detectors_al_res_da2,
    detectors_pcr_da2,
    detectors_tc_da2,
    detectors_timetrace_da2,
    # detectors_electrical_iv_da2_res,
    # detectors_electrical_iv_RT_da2,
    # detectors_electrical_iv_da2_contact_res,
    detectors_electrical_pnrd_iv_da2,
    detectors_electrical_snspd_iv_da2,
)
from wtforms.fields import SubmitField, StringField, BooleanField
from wtforms.validators import DataRequired, Optional

ANALYSIS_FUNCTION_NAMES_SUPPORTED = [
    snspd_iv.__name__,
    pnrd_iv.__name__,
    analyze_snspd_pcr.__name__,
    detector_timetraces.__name__,
    analyze_Tc.__name__,
    detectors_resistor_iv.__name__,
    detector_pcr.__name__,
    detector_histograms.__name__,
    pnrd_noise_threshold.__name__,
]

DA2_ANALYSIS_FUNCTION_NAMES_SUPPORTED = [
    detectors_electrical_iv_rsq_da2.iv_rsq_da2.__name__,
    detectors_al_res_da2.al_res_da2.__name__,
    detectors_pcr_da2.compute_pcr_da2.__name__,
    detectors_tc_da2.compute_tc_da2.__name__,
    detectors_timetrace_da2.timetrace_da2.__name__,
    # detectors_electrical_iv_da2_res.iv_res_da2.__name__,
    # detectors_electrical_iv_RT_da2.iv_RT_da2.__name,
    # detectors_electrical_iv_da2_contact_res.iv_contact_res_da2.__name__,
    detectors_electrical_pnrd_iv_da2.pnrd_iv_da2.__name__,
    detectors_electrical_snspd_iv_da2.snspd_iv_da2.__name__,
]


class MAAFDownloaderForm(FlaskForm):
    # Exactly ONE of these three should be provided
    mask_ids = SelectFieldDropdown("Mask IDs", validators=[Optional()], multiple=True)
    validation_lot_ids = SelectFieldDropdown("Validations Lots", validators=[Optional()], multiple=True)
    run_ids = StringField("Run IDs", validators=[Optional()], render_kw={"placeholder": "[1234, 5432]  or  1234,5432"})

    measurement_ids = StringField(
        "Measurement IDs", validators=[Optional()], render_kw={"placeholder": "[11498441,11498442]  or  11498441,11498442"}
    )
    analysis_function_names = SelectFieldDropdown("Analysis Function Names", validators=[DataRequired()], multiple=True)
    cols_to_flatten = SelectFieldDropdown("JSON Columns to Flatten", multiple=True)
    latest_measurement = BooleanField("Use latest measurement (device/die/wafer)", default=True)
    expand_df = BooleanField("Expand DA1 df to rows", default=False)
    submit = SubmitField("submit")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.analysis_function_names.choices = [(fn, fn) for fn in ANALYSIS_FUNCTION_NAMES_SUPPORTED]
        self.mask_ids.choices = [
            (str(m.id), f"{m.name}-# {m.id}") for m in models.Mask.query.with_entities(models.Mask.name, models.Mask.id).all()
        ]
        self.validation_lot_ids.choices = [
            (str(m.id), f"{m.mask_id} - {m.name} -# {m.id}")
            for m in models.ValidationLot.query.with_entities(
                models.ValidationLot.mask_id, models.ValidationLot.name, models.ValidationLot.id
            ).all()
        ]
        COLS_TO_FLATTEN = [
            "analysis_output",
            "cell_meta",
            "wafer_meta",
            "device_meta",
            "measurement_meta",
            "measurement_test_meta",
        ]
        self.cols_to_flatten.choices = [(col, col) for col in COLS_TO_FLATTEN]
        if not self.is_submitted():
            self.cols_to_flatten.data = ["analysis_output", "wafer_meta"]
            self.latest_measurement.data = True
            self.expand_df.data = False

    @staticmethod
    def _parse_int_list(s: str) -> list[int]:
        s = s.strip()
        if not s:
            return []
        try:
            if s.startswith("["):
                import json

                vals = json.loads(s)
                if not isinstance(vals, list):
                    raise ValueError("not a list")
            else:
                vals = [x for x in s.split(",") if x.strip()]
            vals = [int(x) for x in vals]
            return vals
        except Exception as exc:
            raise ValueError("Expected a list of integers") from exc

    def validate(self, extra_validators=None):
        """Enforce exactly one of mask_ids/run_ids/measurement_ids and parse run/measurement IDs."""
        ok = super().validate(extra_validators)
        if not ok:
            return False

        has_masks = bool(self.mask_ids.data)  # list from multi-select
        has_validation_lot = bool(self.validation_lot_ids.data)
        has_runs = bool(self.run_ids.data and self.run_ids.data.strip())
        has_measurements = bool(self.measurement_ids.data and self.measurement_ids.data.strip())

        filled_count = sum([has_masks, has_validation_lot, has_runs, has_measurements])
        if filled_count != 1:
            msg = "Fill exactly one of: Mask IDs, Run IDs, or Measurement IDs."
            if not has_masks:
                self.mask_ids.errors.append(msg)
            if not has_validation_lot:
                self.validation_lot_ids.errors.append(msg)
            if not has_runs:
                self.run_ids.errors.append(msg)
            if not has_measurements:
                self.measurement_ids.errors.append(msg)
            # Also add the message to whichever were filled together
            if filled_count > 1:
                self.mask_ids.errors.append(msg)
                self.validation_lot_ids.errors.append(msg)
                self.run_ids.errors.append(msg)
                self.measurement_ids.errors.append(msg)
            return False

        # Parse whichever freeform field is present
        if has_runs:
            try:
                self.run_ids_parsed = self._parse_int_list(self.run_ids.data)
            except ValueError:
                self.run_ids.errors.append("Run IDs must be a list of integers, e.g. [1234, 5432] or 1234,5432")
                return False

        if has_measurements:
            try:
                self.measurement_ids_parsed = self._parse_int_list(self.measurement_ids.data)
            except ValueError:
                self.measurement_ids.errors.append(
                    "Measurement IDs must be a list of integers, e.g. [11498441,11498442] or 11498441,11498442"
                )
                return False

        if has_masks:
            # normalize to ints for downstream use (optional but handy)
            try:
                self.mask_ids_parsed = [int(i) for i in self.mask_ids.data]
            except Exception:
                self.mask_ids.errors.append("Mask IDs contain an invalid selection.")
                return False

        if has_validation_lot:
            try:
                self.validation_lots_parsed = [int(i) for i in self.validation_lot_ids.data]
            except Exception:
                self.validation_lot_ids.errors.append("Validation lots contain an invalid selection.")
                return False
        return True


class MAAFDA2DownloaderForm(FlaskForm):
    mask_ids = SelectFieldDropdown("Mask IDs", validators=[DataRequired()], multiple=True)
    analysis_function_names = SelectFieldDropdown("Analysis Function Names", validators=[DataRequired()], multiple=True)
    cols_to_flatten = SelectFieldDropdown("JSON Columns to Flatten", validators=[DataRequired()], multiple=True)
    submit = SubmitField("submit")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.analysis_function_names.choices = [(fn, fn) for fn in DA2_ANALYSIS_FUNCTION_NAMES_SUPPORTED]
        self.mask_ids.choices = [
            (str(m.id), f"{m.name}-# {m.id}") for m in models.Mask.query.with_entities(models.Mask.name, models.Mask.id).all()
        ]
        self.cols_to_flatten.choices = [(col, col) for col in ["analysis_output", "wafer_meta"]]
        self.cols_to_flatten.data = ["analysis_output", "wafer_meta"]
