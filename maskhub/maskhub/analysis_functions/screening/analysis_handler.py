"""
Provides utilities to construct and execute queries against the MaskHub
database for each analysis configuration in the screening pipeline, and
to convert those results into pandas DataFrames.
"""

import io
import logging

from typing import Sequence, Final, Literal
from dataclasses import dataclass, field, asdict

import requests
import pandas as pd

from requests import Session, HTTPError
from sqlalchemy.orm import Query
from sqlalchemy.exc import SQLAlchemyError

from maskhub import models
from maskhub.entities.testsite.utils import wafermap_to_coordinates
from maskhub.analysis_functions.screening.validator import validate_df


def _ensure_list(x: str | list) -> list:
    """It ensures that input is a list."""

    return x if isinstance(x, list) else x.split(",")


@dataclass
class WaferContext:
    """
    Dataclass representing wafer context, including run identifiers and subdie
    information, plus an *internal* cache for the wafer map..

    Attributes
    ----------
    wafer_id:
        Primary key of the wafer in the database.
    run_ids:
        List of run IDs.
    subdie_name:
    dataset_ids:
        List of dataset IDs.

    Internal cache
    --------------
    _all_dies : list[tuple[int, int]] | None
        **Private.**  Lazily populated wafer map.  On first use
        :py:meth:`all_dies` queries the database for the mask’s test-site
        pattern and converts it to a list of ``(x, y)`` coordinates.
        Subsequent calls return the cached list, so every :class:`Analysis`
        instance pays the cost only once.
    """

    wafer_id: int
    run_ids: list[int] | None
    subdie_name: str
    dataset_ids: list[int] | None

    _all_dies: list[tuple[int, int]] | None = field(init=False, default=None)

    def all_dies(self) -> list[tuple[int, int]] | None:
        """
        Return the cached wafer map (list of ``(x, y)``), or ``None`` if the
        wafer has no measurements yet.  Executes a single SQL query the first
        time it is called and stores the result in :pyattr:`_all_dies`.
        """

        if self._all_dies is not None:
            return self._all_dies

        wafer_mask = (
            models.Mask.query
            # .join(models.Cell)
            .join(models.Device)
            .join(models.Measurement)
            .join(models.Die)
            .join(models.Wafer)
            .filter(models.Wafer.id == self.wafer_id)
            .first()
        )

        self._all_dies = None if wafer_mask is None else wafermap_to_coordinates(wafer_mask.testsite)

        return self._all_dies

    def dies_df(self) -> pd.DataFrame | None:
        """Return a datraframe of all dies on the wafer."""

        if not self.all_dies:
            raise ValueError("No measurment is associated with this wafer yet!")

        return pd.DataFrame(self.all_dies(), columns=["die_x", "die_y"])


class Analysis:
    """
    An *analysis* is defined by the function executed on-chip
    (``function_name``) and the JSON output/parameters it produces.  Upon
    instantiation the class:

    1.  Builds the appropriate SQLAlchemy query (`_get_analysis_query`),
    2.  Executes it immediately (`get_dataframe`),
    3.  Caches the resulting `pandas.DataFrame` in :pyattr:`df`.

    Parameters
    ----------
    wafer_context:
        Context specifying wafer, runs, and sub-die of interest.
    id:
        User-defined identifier that will be used as the key in the *analyses*
        dict returned by :pyfunc:`build_analyses`.
    function_name:
        Name of the analysis function stored in the database
        (e.g. ``"ring_bs"`` or ``"circuit_loss"``).
    parameters:
        Keys inside the ``Analysis.output`` JSON column that should be fetched.
    device_name:
        Restrict results to one or more specific device names.
    device_group_name:
        Restrict results to one or more device groups.
    measurement_type:
        When querying the database, limit results to a single measurement
        type—for example ``"loss"`` or ``"ring"``, ensuring downstream
        analyses receive homogeneous data.
    file_id:
        Attachment ID of a pre‑computed analysis file in MaskHub.
        If supplied, the dataframe is loaded directly from this file and all
        database‑query arguments (*function_name*, *parameters*, etc.) are
        ignored.

    Attributes
    ----------
    df:
        The queried data with columns:
        ``die_x``, ``die_y``, ``device_name``, *<parameters…>*.
    """

    _FILE_URL: Final[str] = "https://maskhub.psiquantum.com/api/v2/attachments/{file_id}/file"

    def __init__(
        self,
        *,
        wafer_context: WaferContext,
        id: str | int,
        function_name: str | None = None,
        parameters: str | list[str] | None = None,
        device_name: str | list[str] | None = None,
        device_group_name: str | list[str] | None = None,
        measurement_type: str | None = None,
        file_id: int | str | None = None,
        session: Session | None = None,
    ) -> None:
        self.id = id
        self.wafer_context = wafer_context

        if file_id:
            self._session: Session = session or requests.Session()
            self.file_id = file_id
            self.df = self._get_dataframe_from_file()
            return

        self.function_name = function_name
        self.parameters = _ensure_list(parameters)

        self.device_name = device_name
        self.device_group_name = device_group_name
        self.measurement_type = measurement_type

        self.df, self.full_df = self.get_dataframes()
        self.other_tables = self.find_measurement_analysis_mismatch()

    def _cntx(self) -> str:
        """Return the context of analysis."""
        return f"Analysis id '{str(self.id)}' |\n"

    def _config(self) -> dict:
        """Return just the constructor arguments that define this Analysis."""
        return {
            "id": self.id,
            "wafer_context": asdict(self.wafer_context),
            "function_name": getattr(self, "function_name", None),
            "parameters": getattr(self, "parameters", None),
            "device_name": getattr(self, "device_name", None),
            "device_group_name": getattr(self, "device_group_name", None),
            "measurement_type": getattr(self, "measurement_type", None),
            "file_id": getattr(self, "file_id", None),
        }

    def to_dict(self, *, orient: str = "list") -> dict:
        """
        Return a JSON‑serialisable dict representing the current state.

        Parameters
        ----------
        orient
            `pandas.DataFrame.to_json` orientation (`"split"` keeps dtypes).

        Notes
        -----
        The HTTP session and other transient/private attributes are **not**
        included; they are recreated on load.
        """

        other_tables = getattr(self, "other_tables", {})

        return {
            "config": self._config(),
            "df": self.df.to_dict(orient=orient),
            "other_tables": {k: v.to_dict(orient=orient) for k, v in other_tables.items()},
        }

    def _get_measurment_query(self, analysis_measurement_type: str | None = None) -> Query:
        """
        Construct the SQLAlchemy `Query` that fetches **raw measurement IDs**
        for every device matching the current wafer/run filters.

        Join path
        ---------
        ``Wafer → Die → Measurement → Run → Device → Cell
           → device_device_group_association → DeviceGroup``

        Returns
        -------
        sqlalchemy.orm.Query
            Query selecting ``die_x``, ``die_y``, ``device_name`` and
            ``measurement_id``.

        Notes
        -----
        The query is **not** executed here; see
        :pyfunc:`_get_measurement_dataframe`.
        """
        query = (
            models.Wafer.query.join(models.Die)
            .join(models.Measurement)
            .join(models.Run)
            .join(models.Device)
            .join(models.Cell)
            .join(models.device_device_group_association)
            .join(models.DeviceGroup)
            .filter(models.Wafer.id == self.wafer_context.wafer_id)
        )

        if self.wafer_context.run_ids and self.wafer_context.dataset_ids:
            raise ValueError("Screening cannot run with both run_ids and dataset_id")
        elif self.wafer_context.run_ids:
            query = query.filter(models.Run.id.in_(self.wafer_context.run_ids))
        elif self.wafer_context.dataset_ids:
            query = query.join(models.DataSet, models.Measurement.data_sets).filter(models.DataSet.id.in_(self.wafer_context.dataset_ids))

        if self.device_name is not None:
            query = query.filter(models.Cell.name.in_(_ensure_list(self.device_name)))
        if self.device_group_name is not None:
            query = query.filter(models.DeviceGroup.name.in_(_ensure_list(self.device_group_name)))
        if analysis_measurement_type is not None:
            query = query.filter(models.Measurement.type == analysis_measurement_type)

        query = query.with_entities(models.Die.x, models.Die.y, models.Cell.name, models.Measurement.id)

        return query

    def _get_analysis_query(self) -> Query:
        """
        Construct the SQLAlchemy `Query` object for this analysis.

        The join path is slightly different for the special-case
        ``function_name == "circuit_loss"``; all other analyses go through the
        ``measurement_analysis_association`` M2M table.

        Join path
        ---------
        ``Wafer → Die → Measurement → Run → Device → Cell
           → device_device_group_association → DeviceGroup``

        The final hop to **Analysis** depends on *function_name*:

        * If ``function_name == "circuit_loss"`` the `Analysis`
          row has a direct foreign-key (`die_id`) to *Die*.
        * Otherwise it is reached through the many-to-many table
          ``measurement_analysis_association``.

        Returns
        -------
        sqlalchemy.orm.Query
            Fully-specified query selecting *die_x*, *die_y*, *device_name* and
            the requested JSON parameters.

        Notes
        -----
        The query is **not** executed here; see
        :pyfunc:`_get_analysis_dataframe`.
        """

        # ------------------------------------------------------------------ #
        # Base query
        # ------------------------------------------------------------------ #
        query = (
            models.Wafer.query.join(models.Die)
            .join(models.Measurement)
            .join(models.Run)
            .join(models.Device)
            .join(models.Cell)
            .join(models.device_device_group_association)
            .join(models.DeviceGroup)
            .filter(models.Wafer.id == self.wafer_context.wafer_id)
            .filter(models.Analysis.function_name == self.function_name)
            .filter(models.Analysis.is_bad.is_(False))
            .filter(models.Analysis.is_por.is_(False))
            .filter(models.Analysis.is_latest.is_(True))
        )

        if self.wafer_context.run_ids and self.wafer_context.dataset_ids:
            raise ValueError("Screening cannot run with both run_ids and dataset_ids")
        elif self.wafer_context.run_ids:
            query = query.filter(models.Run.id.in_(self.wafer_context.run_ids))
        elif self.wafer_context.dataset_ids:
            query = query.join(models.DataSet, models.Measurement.data_sets).filter(models.DataSet.id.in_(self.wafer_context.dataset_ids))

        query = query.distinct()

        if self.measurement_type is not None:
            query = query.filter(models.Measurement.type == self.measurement_type)

        # ------------------------------------------------------------------
        # Path-specific join to Analysis
        # ------------------------------------------------------------------
        if self.function_name == "circuit_loss":
            # direct FK path
            query = query.join(models.Analysis, models.Analysis.die_id == models.Die.id)

        else:
            # through measurement–analysis association
            m2a = models.measurement_analysis_association
            query = query.join(m2a).join(models.Analysis, m2a.c.analysis_id == models.Analysis.id)
            if self.device_name is not None:
                query = query.filter(models.Cell.name.in_(_ensure_list(self.device_name)))

            if self.device_group_name is not None:
                query = query.filter(models.DeviceGroup.name.in_(_ensure_list(self.device_group_name)))

        # ------------------------------------------------------------------
        # Final projection
        # ------------------------------------------------------------------
        dynamic_json_cols = [models.Analysis.output[p] for p in self.parameters]

        query = query.with_entities(
            models.Die.x,
            models.Die.y,
            models.Cell.name,
            models.DeviceGroup.name,
            *dynamic_json_cols,
            models.Analysis.die_id,
            models.Measurement.id,
            models.Measurement.type,
            models.Analysis.id,
        )
        return query

    def _extract_analysis_measurment_type(self, analysis_df: pd.DataFrame) -> str:
        """
        Validate and return the sole measurement type in *analysis_df*.

        The helper asserts that ``analysis_measurement_type`` contains exactly
        one unique value, drops that column in place, and returns the value.
        """

        measurment_type_col = analysis_df.pop("analysis_measurement_type")

        analysis_measurement_types = measurment_type_col.unique()

        if len(analysis_measurement_types) != 1:
            types_str = ", ".join(analysis_measurement_types)
            raise ValueError(
                f"{self._cntx()}"
                "Expected exactly one 'measurement_type', "
                f"but found {len(analysis_measurement_types)} ({types_str}). "
                "Please filter the analysis by passing the desired "
                "`measurement_type` argument to the Analysis object."
            )

        return next(iter(analysis_measurement_types))

    def _extract_analysis_function_level(self, analysis_df: pd.DataFrame) -> Literal["measurement", "die"]:
        """
        Determine whether the analysis is measurement‑level or die‑level.

        The helper inspects the ``analysis_die_id`` column produced by
        `_get_analysis_dataframe`:

        * all NaN  →  **measurement**‑level (one row per measurement)
        * all non‑NaN  →  **die**‑level (one row per die)
        * mixed values  →  inconsistent input → ``ValueError``

        The function drops ``analysis_die_id`` in place and returns the level.
        """

        die_id_col = analysis_df.pop("analysis_die_id")

        if die_id_col.isna().all():
            return "measurement"

        elif die_id_col.notna().all():
            return "die"

        raise ValueError(f"{self._cntx()}Mix of measuerment-level and die-level analysis not supported")

    def _get_analysis_dataframe(self) -> tuple[pd.DataFrame, str, Literal["measurement", "die"]]:
        """
        Execute the analysis query and build a DataFrame of results.

        This method retrieves analysis data for each device on the wafer and
        performs post-processing steps:

        - Deduplicates entries by keeping the latest analysis per
          (die_x, die_y, device_name)
        - Collects all analysis IDs for each device into a list
        - Determines the analysis granularity (measurement-level or die-level)

        Returns
        -------
        df:
            Processed analysis results with columns:
            ``die_x``, ``die_y``, ``device_name``, requested parameters,
            ``analysis_id`` (latest), and ``analysis_ids`` (all IDs).
        measurement_type:
            The measurement type associated with this analysis.
        level:
            Indicates whether the analysis is performed at the measurement or
            die level.
        """

        query = self._get_analysis_query()

        try:
            data: Sequence[tuple] = query.all()
        except SQLAlchemyError:
            raise

        if not data:
            raise ValueError("Query returned zero rows.")

        columns = [
            "die_x",
            "die_y",
            "device_name",
            "device_group_name",
            *self.parameters,
            "analysis_die_id",
            "analysis_measurement_id",
            "analysis_measurement_type",
            "analysis_id",
        ]

        df = pd.DataFrame(
            data,
            columns=columns,
        )

        validate_df(
            df,
            required_cols=columns,
            numeric_cols=["die_x", "die_y"],
            context=f"Analysis(id={self.id})",
        )

        analysis_measurement_type = self._extract_analysis_measurment_type(df)
        analysis_level = self._extract_analysis_function_level(df)

        # ------------------------------------------------------------
        # Get all analysis ids for each device on a die.
        # ------------------------------------------------------------
        cols = ["die_x", "die_y", "device_name"]
        all_analysis_per_die = df.groupby(cols, as_index=False).agg(analysis_ids=("analysis_id", list))

        # ------------------------------------------------------------
        # Filter on last analysis id
        # ------------------------------------------------------------
        idx = df.groupby(cols)["analysis_id"].idxmax()
        df = df.loc[idx].reset_index(drop=True)

        # ------------------------------------------------------------
        # Merge all infos
        # ------------------------------------------------------------
        df = pd.merge(df, all_analysis_per_die, on=cols, how="outer")

        return df, analysis_measurement_type, analysis_level

    def _get_measurement_dataframe(
        self,
        analysis_measurement_type: str | None,
    ) -> pd.DataFrame:
        """
        Execute the measurement query and build a DataFrame of results.

        This method retrieves all measurement IDs for devices matching
        the wafer/run context and optionally filters by measurement type.
        It then find all measurement duplications into a list and keeps the
        latest one.

        Parameters
        ----------
        analysis_measurement_type:
            Optional filter to limit measurements to a specific type.

        Returns
        -------
        pandas.DataFrame
            Measurement results with columns:
            ``die_x``, ``die_y``, ``device_name``, ``measurement_id`` (latest),
            and ``measurement_ids`` (list of all related measurement IDs).
        """

        query = self._get_measurment_query(analysis_measurement_type)

        try:
            data: Sequence[tuple] = query.all()
        except SQLAlchemyError:
            raise

        if not data:
            raise ValueError("Query returned zero rows.")

        columns = [
            "die_x",
            "die_y",
            "device_name",
            "measurement_id",
        ]

        df = pd.DataFrame(data, columns=columns)

        validate_df(
            df,
            required_cols=columns,
            numeric_cols=["die_x", "die_y"],
            context=f"Analysis(id={self.id})",
        )

        cols = ["die_x", "die_y", "device_name"]
        # ------------------------------------------------------------
        # Get all measurment ids for each device on a die.
        # ------------------------------------------------------------
        all_measurments = df.groupby(cols, as_index=False).agg(measurement_ids=("measurement_id", list))
        # ------------------------------------------------------------
        # Get the latest measurement id for a device on a die.
        # ------------------------------------------------------------
        idx = df.groupby(cols)["measurement_id"].idxmax()
        df = df.loc[idx].reset_index(drop=True)

        # ------------------------------------------------------------
        # Merge all infos
        # ------------------------------------------------------------
        df = pd.merge(df, all_measurments, on=cols, how="outer")

        return df

    def _get_dataframe_from_file(
        self,
        *,
        timeout: float = 10.0,
    ) -> pd.DataFrame:
        """
        Download the CSV attachment `file_id` and return it as a DataFrame.

        Parameters
        ----------
        timeout:
            Seconds to wait for the HTTP response before timing out. Default is
            10s.

        Raises
        ------
        HTTPError
            If the server replies with a non-2xx status code or any network
            problem occurs.
        pd.errors.EmptyDataError
            If the download succeeds but the file is empty.
        """
        url = self._FILE_URL.format(file_id=self.file_id)

        try:
            resp = self._session.get(url, timeout=timeout)
            # converts bad status -> HTTPError
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise HTTPError(f"Error fetching file {self.file_id!r} from MaskHub") from exc

        if not resp.content:
            raise pd.errors.EmptyDataError(f"Downloaded file {self.file_id!r} is empty.")

        return pd.read_csv(io.BytesIO(resp.content))

    def get_dataframes(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        """
        Assemble and return the two DataFrames produced by an
        :class:`Analysis` instance.

        Workflow
        --------
        1. Create *analysis_df* (latest analysis per device or per die) and
           *measurement_df* (latest measurement per device, plus all IDs).
        2. Outer‑join the wafer map with *analysis_df* on
          ``["die_x", "die_y"]`` -> **df**.
        3. Outer‑join **df** with *measurement_df* on
           ``["die_x", "die_y", "device_name"]`` → **full_df**.
        4. Drop helper columns ``analysis_measurement_id``, ``analysis_id``,
           and ``analysis_ids`` from **df**.
        5. If the analysis is *die‑level*, collapse **df** to one row per die,
           delete ``device_name``, and add a ``device_group_name`` column.

        Returns
        -------
        df:
            Wafer map enriched with analysis results.
            * **Device‑level analyses** – columns include ``die_x``, ``die_y``,
              ``device_name`` and the requested parameters.
            * **Die‑level analyses** – one row per die with the requested
              parameters plus ``device_group_name``.
        full_df:
            **df** plus measurement metadata:
            ``measurement_id`` (latest) and ``measurement_ids`` (all IDs).

        Notes
        -----
        Both joins use ``how="outer"``, so missing analyses or measurements
        appear as ``NaN`` or empty lists.
        """

        keys = ["die_x", "die_y"]

        analysis_df, analysis_measurement_type, analysis_level = self._get_analysis_dataframe()
        measurement_df = self._get_measurement_dataframe(analysis_measurement_type)

        df = pd.merge(
            self.wafer_context.dies_df(),
            analysis_df,
            # WARN: you may want to change this.
            on=keys,
            how="outer",
        )

        full_df = pd.merge(df, measurement_df, on=keys + ["device_name"], how="outer")

        df = df.drop(columns=["analysis_measurement_id", "analysis_ids"])
        if analysis_level == "die":
            df = df.drop_duplicates(subset=["die_x", "die_y", "analysis_id"])
            df = df.drop(columns=["device_name"])
        else:
            df = df.drop(columns=["device_group_name"])
        df = df.drop(columns=["analysis_id"])

        return df, full_df

    def find_measurement_analysis_mismatch(
        self, *, sample_rows: int = 20, sep_char: str = "─", logger: None = None, show_samples: bool = True
    ) -> dict[str, pd.DataFrame]:
        """
        Inspect `self.full_df` for inconsistencies between measurements and
        analyses and return a dict with four DataFrames:

        * ``missing_analysis_with_meas``: measurement present, analysis missing
        * ``missing_analysis_no_meas``: neither measurement nor analysis
        * ``analysis_duplicates``: >1 analysis IDs for same device
        * ``measurement_duplicates`': >1 measurement IDs for same device

        Parameters
        ----------
        show_samples:
            If *True*, log up to ``sample_rows`` offending rows per category.
        sample_rows:
            How many rows to log when ``show_samples`` is enabled.
        logger:
            Existing logger to use.  Defaults to
            ``logging.getLogger(__name__)``.
        sep_char:
            Unicode character that draws the separator line in the log output.

        Returns
        -------
        dict
            Mapping *category → offending‑rows DataFrame*.
            Categories are always present; the value is empty when nothing
            matches.
        """
        if logger is None:
            logger = logging.getLogger(__name__)

        tables: dict[str, pd.DataFrame] = {}

        # ------------------------------------------------------------------
        # Helper: collect rows + optionally write a short report
        # ------------------------------------------------------------------
        def _collect(category: str, mask: pd.Series) -> None:
            df_cat = self.full_df.loc[mask].copy()
            tables[category] = df_cat  # even if empty → stable API

            if not show_samples or df_cat.empty:
                return

            sample_str = df_cat.head(sample_rows).to_string(index=False)
            sep_line = sep_char * max(100, max(len(line) for line in sample_str.splitlines()))

            logger.warning("%s", sep_line)
            logger.warning(
                "[Analysis %s] %s – %d row%s",
                self.id,
                category.replace("_", " ").title(),
                len(df_cat),
                "" if len(df_cat) == 1 else "s",
            )
            logger.warning("\n%s", sample_str)

        # ------------------------------------------------------------------
        # Build all four tables
        # ------------------------------------------------------------------
        # Missing analysis but **with** at least one measurement
        _collect(
            "missing_analysis_with_meas",
            self.full_df["measurement_id"].notna() & self.full_df["analysis_id"].isna(),
        )

        # Missing analysis and **no** measurement
        _collect(
            "missing_analysis_no_meas",
            self.full_df["measurement_id"].isna() & self.full_df["analysis_id"].isna(),
        )

        # Duplicate analyses
        _collect(
            "analysis_duplicates",
            self.full_df["analysis_ids"].apply(lambda x: isinstance(x, list) and len(x) > 1),
        )

        # Duplicate measurements
        _collect(
            "measurement_duplicates",
            self.full_df["measurement_ids"].apply(lambda x: isinstance(x, list) and len(x) > 1),
        )

        return tables


def build_analyses(wafer_context: WaferContext, analysis_configs: list[dict]) -> dict[int | str, Analysis]:
    """
    Executes the analysis stage of the screening pipeline by creating
    Analysis objects based on a list of analysis configurations.

    Parameters
    ----------
    wafer_context:
        Context shared by all analyses in the batch.
    analysis_configs:
        Each dict **must** contain at least the keys ``"id"``,
        ``"function_name"``, and ``"parameters"``. Any additional
        keys are forwarded verbatim to :class:`Analysis`.

    Returns
    -------
    dict
        Mapping ``config["id"]  ->  Analysis``.  IDs are preserved exactly as
        given (they may be strings or integers).
    """

    analyses: dict[int | str, Analysis] = {}
    for analysis_cfg in analysis_configs:
        a_id = analysis_cfg.get("id", None)

        if a_id is None:
            raise ValueError("Analysis config should contains id")

        if a_id in analyses:
            raise ValueError("`id` is already exist you should pick a unique id")
        analyses[a_id] = Analysis(
            wafer_context=wafer_context,
            **analysis_cfg,
        )

    return analyses
