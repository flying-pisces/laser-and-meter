import io
from PIL import Image
from typing import NamedTuple, Optional


class AnalysisFunctionOutput(NamedTuple):
    """
    Summary
        Every analysis function returns an output field and an optional meta field. To add a visual,
        an analysis function must return a summary plot and optional supplementary plots.

    Args:
        output: dict (required) - a reportable set of output parameters that will be used in
            downstream pipelines like reporting and compact models.
            Cannot contain a nested iterable or mapping with depth more than two.
        summary_plot: io.BytesIO (required) - main plot content; shows up as thumbnail in UI
        meta: dict (optional) - additional information pertinent to analysis used for debugging/tracking
        supplementary_plots: dict[str, io.BytesIO] (optional) - additional plots used for analysis
        is_bad: bool (optional) - whether the analysis should be marked as bad
        is_por: bool (optional) - whether the analysis should be marked as a point of record (POR)
        report_contents: io.BytesIO (optional) - store a report to download as excel
        measurement_id: int (optional) - measurement ID for which analysis was run
        die_id: int (optional) - die ID for which analysis was run
        wafer_id: int (optional) - wafer ID for which analysis was run
        run_id: int (optional) - run ID for which analysis was run
        subassembly_id: int (optional) - subassembly ID for which analysis was run
        dataset_id: int (optional) - dataset ID for which analysis was run
        device: int (optional) - device ID for which analysis was run
        device_group_id: int (optional) - device group ID for which analysis was run
        attachment_id: int (optional) - attachment ID for which analysis was run

    Important:
        - Exactly one of the model ID keys should be populated.
        - For anything above device/measurement level, it is REQUIRED to add a :code:`"measurement_ids"`
          key which contains the measurements used for the analysis to the `meta`
          dictionary for traceability and cross tapeout comparisons.
        - If developing a high level analysis, it
          is recommended to add an :code:`"analysis_ids"` key to the meta dictionary
          where the value is the list of the analysis IDs used.
        - Does not support numpy or pandas encoding - convert to list or dictionaries as needed.

            * For pandas: ``df.replace(np.nan, None).to_dict(orient='list')``
            * For numpy: ``np.where(np.isnan(array), None, array).tolist()``

        - Should return a JSON-valid output (no ``tuple``, ``np.nan``, or other invalid types).
    """

    output: dict
    summary_plot: io.BytesIO
    meta: Optional[dict] = {}
    supplementary_plots: Optional[dict[str, io.BytesIO]] = {}
    is_bad: Optional[bool] = False
    is_por: Optional[bool] = False
    report_contents: Optional[io.BytesIO] = None
    measurement_id: Optional[int] = None
    die_id: Optional[int] = None
    wafer_id: Optional[int] = None
    run_id: Optional[int] = None
    subassembly_id: Optional[int] = None
    dataset_id: Optional[int] = None
    device_id: Optional[int] = None
    device_group_id: Optional[int] = None
    attachment_id: Optional[int] = None

    def show_summary_plot(self):
        from IPython.display import display

        im = Image.open(self.summary_plot)
        display(im.convert("RGB"))

    def show_supplementary_plots(self):
        from IPython.display import display

        for plot in self.supplementary_plots.values():
            im = Image.open(plot)
            display(im.convert("RGB"))
