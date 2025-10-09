"""Added AMZI splitter error view

Revision ID: d50990a2d979
Revises: 81bdd2e8be63
Create Date: 2024-01-15 22:16:25.207907

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'd50990a2d979'
down_revision = '81bdd2e8be63'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    if conn.dialect.name == 'postgresql':
        conn.execute(
            sa.text(
                """
                DROP VIEW IF EXISTS public.analysis_amzi_splitter_error;
                CREATE VIEW public.analysis_amzi_splitter_error AS (
                    WITH amzi_splitter_error_analysis AS (
                        SELECT
                            -- Analysis context fields
                            analysis.id analysis_id,
                            analysis.timestamp analysis_timestamp,
                            analysis.function_name analysis_function_name,
                            analysis.is_bad analysis_is_bad,
                            analysis.is_por analysis_is_por,
                            analysis.is_latest analysis_is_latest,
                            'measurement' analysis_trigger_model,
                            analysis.measurement_id measurement_id,
                            -- Outputs (not found elsewhere in db)
                            (analysis.output -> 'r2_splitter_error') r2_splitter_error_radians,
                            (analysis.output -> 'center_splitter_error') center_splitter_error_radians,
                            (analysis.output -> 'herald_splitter_error') herald_splitter_error_radians,
                            (analysis.output -> 'optimal_wavelength_nm') optimal_wavelength_nm,
                            (analysis.output -> 'signal_splitter_error') signal_splitter_error_radians,
                            (analysis.output -> 'optimal_splitter_error') optimal_splitter_error_radians,
                            (analysis.output -> 'r2_cross_power_fraction') r2_cross_power_fraction,
                            (analysis.output -> 'center_cross_power_fraction') center_cross_power_fraction,
                            (analysis.output -> 'herald_cross_power_fraction') herald_cross_power_fraction,
                            (analysis.output -> 'signal_cross_power_fraction') signal_cross_power_fraction,
                            (analysis.output -> 'optimal_cross_power_fraction') optimal_cross_power_fraction,
                            -- Parameters (not found elsewhere in db)
                            (analysis.parameters -> 'num_samples') num_samples,
                            (analysis.parameters -> 'polyfit_degree') polyfit_degree,
                            (analysis.parameters -> 'noise_floor_dbm') noise_floor_dbm,
                            (analysis.parameters -> 'polyfit_window_nm') polyfit_window_nm,
                            (analysis.parameters -> 'find_peaks_distance') find_peaks_distance,
                            (analysis.parameters -> 'center_wavelength_nm') center_wavelength_nm,
                            (analysis.parameters -> 'herald_wavelength_nm') herald_wavelength_nm,
                            (analysis.parameters -> 'signal_wavelength_nm') signal_wavelength_nm,
                            (analysis.parameters -> 'smooth_polyfit_degree') smooth_polyfit_degree,
                            (analysis.parameters -> 'smooth_rolling_window_nm') smooth_rolling_window_nm,
                            (analysis.parameters -> 'peak_index_clipping_factor') peak_index_clipping_factor
                        FROM analysis
                        WHERE analysis.function_name = 'amzi_splitter_error'
                    )
                    SELECT
                        test_station.id test_station_id,
                        test_station.name test_station_name,
                        project.id project_id,
                        project.name project_name,
                        lot.id lot_id,
                        lot.name lot_name,
                        wafer.id wafer_id,
                        wafer.name wafer_name,
                        mask.id mask_id,
                        mask.name mask_name,
                        run.id run_id,
                        run.name run_name,
                        run.timestamp run_timestamp,
                        run.is_bad run_is_bad,
                        run.is_por run_is_por,
                        device_group.id device_group_id,
                        device_group.name device_group_name,
                        cell.id cell_id,
                        die.id die_id,
                        device.x device_x,
                        device.y device_y,
                        die.x die_x,
                        die.y die_y,
                        device.id device_id,
                        cell.name device_name,
                        measurement.type measurement_type,
                        measurement.is_bad measurement_is_bad,
                        measurement.is_por measurement_is_por,
                        cell.meta ->> 'measurement_analysis_type' analysis_type, -- convert to text | need for cross-tapeout
                        amzi_splitter_error_analysis.analysis_id,
                        amzi_splitter_error_analysis.analysis_timestamp,
                        amzi_splitter_error_analysis.analysis_function_name,
                        amzi_splitter_error_analysis.analysis_is_bad,
                        amzi_splitter_error_analysis.analysis_is_por,
                        amzi_splitter_error_analysis.analysis_is_latest,
                        amzi_splitter_error_analysis.analysis_trigger_model,
                        amzi_splitter_error_analysis.measurement_id,
                        CASE WHEN amzi_splitter_error_analysis.optimal_wavelength_nm = 'null' THEN NULL ELSE amzi_splitter_error_analysis.optimal_wavelength_nm::numeric END AS optimal_wavelength_nm,
                        CASE WHEN amzi_splitter_error_analysis.r2_splitter_error_radians = 'null' THEN NULL ELSE amzi_splitter_error_analysis.r2_splitter_error_radians::numeric END AS r2_splitter_error_radians,
                        CASE WHEN amzi_splitter_error_analysis.center_splitter_error_radians = 'null' THEN NULL ELSE amzi_splitter_error_analysis.center_splitter_error_radians::numeric END AS center_splitter_error_radians,
                        CASE WHEN amzi_splitter_error_analysis.herald_splitter_error_radians = 'null' THEN NULL ELSE amzi_splitter_error_analysis.herald_splitter_error_radians::numeric END AS herald_splitter_error_radians,
                        CASE WHEN amzi_splitter_error_analysis.signal_splitter_error_radians = 'null' THEN NULL ELSE amzi_splitter_error_analysis.signal_splitter_error_radians::numeric END AS signal_splitter_error_radians,
                        CASE WHEN amzi_splitter_error_analysis.optimal_splitter_error_radians = 'null' THEN NULL ELSE amzi_splitter_error_analysis.optimal_splitter_error_radians::numeric END AS optimal_splitter_error_radians,
                        CASE WHEN amzi_splitter_error_analysis.r2_cross_power_fraction = 'null' THEN NULL ELSE amzi_splitter_error_analysis.r2_cross_power_fraction::numeric END AS r2_cross_power_fraction,
                        CASE WHEN amzi_splitter_error_analysis.center_cross_power_fraction = 'null' THEN NULL ELSE amzi_splitter_error_analysis.center_cross_power_fraction::numeric END AS center_cross_power_fraction,
                        CASE WHEN amzi_splitter_error_analysis.herald_cross_power_fraction = 'null' THEN NULL ELSE amzi_splitter_error_analysis.herald_cross_power_fraction::numeric END AS herald_cross_power_fraction,
                        CASE WHEN amzi_splitter_error_analysis.signal_cross_power_fraction = 'null' THEN NULL ELSE amzi_splitter_error_analysis.signal_cross_power_fraction::numeric END AS signal_cross_power_fraction,
                        CASE WHEN amzi_splitter_error_analysis.optimal_cross_power_fraction = 'null' THEN NULL ELSE amzi_splitter_error_analysis.optimal_cross_power_fraction::numeric END AS optimal_cross_power_fraction,
                        CASE WHEN amzi_splitter_error_analysis.num_samples = 'null' THEN NULL ELSE amzi_splitter_error_analysis.num_samples::integer END AS num_samples,
                        CASE WHEN amzi_splitter_error_analysis.polyfit_degree = 'null' THEN NULL ELSE amzi_splitter_error_analysis.polyfit_degree::integer END AS polyfit_degree,
                        CASE WHEN amzi_splitter_error_analysis.noise_floor_dbm = 'null' THEN NULL ELSE amzi_splitter_error_analysis.noise_floor_dbm::numeric END AS noise_floor_dbm,
                        CASE WHEN amzi_splitter_error_analysis.polyfit_window_nm = 'null' THEN NULL ELSE amzi_splitter_error_analysis.polyfit_window_nm::numeric END AS polyfit_window_nm,
                        CASE WHEN amzi_splitter_error_analysis.find_peaks_distance = 'null' THEN NULL ELSE amzi_splitter_error_analysis.find_peaks_distance::numeric END AS find_peaks_distance,
                        CASE WHEN amzi_splitter_error_analysis.center_wavelength_nm = 'null' THEN NULL ELSE amzi_splitter_error_analysis.center_wavelength_nm::numeric END AS center_wavelength_nm,
                        CASE WHEN amzi_splitter_error_analysis.herald_wavelength_nm = 'null' THEN NULL ELSE amzi_splitter_error_analysis.herald_wavelength_nm::numeric END AS herald_wavelength_nm,
                        CASE WHEN amzi_splitter_error_analysis.signal_wavelength_nm = 'null' THEN NULL ELSE amzi_splitter_error_analysis.signal_wavelength_nm::numeric END AS signal_wavelength_nm,
                        CASE WHEN amzi_splitter_error_analysis.smooth_polyfit_degree = 'null' THEN NULL ELSE amzi_splitter_error_analysis.smooth_polyfit_degree::integer END AS smooth_polyfit_degree,
                        CASE WHEN amzi_splitter_error_analysis.smooth_rolling_window_nm = 'null' THEN NULL ELSE amzi_splitter_error_analysis.smooth_rolling_window_nm::numeric END AS smooth_rolling_window_nm,
                        CASE WHEN amzi_splitter_error_analysis.peak_index_clipping_factor = 'null' THEN NULL ELSE amzi_splitter_error_analysis.peak_index_clipping_factor::numeric END AS peak_index_clipping_factor
                    FROM amzi_splitter_error_analysis
                    INNER JOIN measurement
                        ON amzi_splitter_error_analysis.measurement_id = measurement.id
                    INNER JOIN device
                        ON measurement.device_id = device.id
                    INNER JOIN cell
                        ON device.cell_id = cell.id
                    INNER JOIN die
                        ON measurement.die_id = die.id
                    INNER JOIN device_device_group_association dga
                        ON device.id = dga.device_id
                    INNER JOIN device_group
                        ON dga.device_group_id = device_group.id
                    INNER JOIN run
                        ON measurement.run_id = run.id
                    INNER JOIN mask
                        ON cell.mask_id = mask.id
                    INNER JOIN wafer
                        ON die.wafer_id = wafer.id
                    INNER JOIN lot
                        ON wafer.lot_id = lot.id
                    INNER JOIN project
                        ON lot.project_id = project.id
                    INNER JOIN test_station
                        ON measurement.teststation_id = test_station.id
                );
                """
            )
        )


def downgrade():
    conn = op.get_bind()
    if conn.dialect.name == 'postgresql':
        conn.execute(
            sa.text(
                """
                DROP VIEW public.analysis_amzi_splitter_error;
                """
            )
        )
