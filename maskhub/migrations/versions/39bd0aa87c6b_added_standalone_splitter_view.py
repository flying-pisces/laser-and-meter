"""Added standalone splitter view

Revision ID: 39bd0aa87c6b
Revises: d50990a2d979
Create Date: 2024-01-16 08:29:22.352507

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '39bd0aa87c6b'
down_revision = 'd50990a2d979'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    if conn.dialect.name == 'postgresql':
        conn.execute(
            sa.text(
                """
                DROP VIEW IF EXISTS public.analysis_standalone_splitter;
                CREATE VIEW public.analysis_standalone_splitter AS (
                    WITH standalone_splitter_analysis AS (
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
                            (analysis.output -> 'r2_crosstalk_db') r2_crosstalk,
                            (analysis.output -> 'r2_coupling_angle') r2_coupling_angle,
                            (analysis.output -> 'r2_splitter_error') r2_splitter_error,
                            (analysis.output -> 'center_crosstalk_db') center_crosstalk_db,
                            (analysis.output -> 'herald_crosstalk_db') herald_crosstalk_db,
                            (analysis.output -> 'r2_input_gc_diff_db') r2_input_gc_diff,
                            (analysis.output -> 'signal_crosstalk_db') signal_crosstalk_db,
                            (analysis.output -> 'optimal_crosstalk_db') optimal_crosstalk_db,
                            (analysis.output -> 'r2_output_gc_diff_db') r2_output_gc_diff,
                            (analysis.output -> 'center_coupling_angle') center_coupling_angle_radians,
                            (analysis.output -> 'center_splitter_error') center_splitter_error_radians,
                            (analysis.output -> 'herald_coupling_angle') herald_coupling_angle_radians,
                            (analysis.output -> 'herald_splitter_error') herald_splitter_error_radians,
                            (analysis.output -> 'optimal_wavelength_nm') optimal_wavelength_nm,
                            (analysis.output -> 'signal_coupling_angle') signal_coupling_angle_radians,
                            (analysis.output -> 'signal_splitter_error') signal_splitter_error_radians,
                            (analysis.output -> 'optimal_coupling_angle') optimal_coupling_angle_radians,
                            (analysis.output -> 'optimal_splitter_error') optimal_splitter_error_radians,
                            (analysis.output -> 'r2_average_total_power') r2_average_total_power,
                            (analysis.output -> 'center_input_gc_diff_db') center_input_gc_diff_db,
                            (analysis.output -> 'herald_input_gc_diff_db') herald_input_gc_diff_db,
                            (analysis.output -> 'r2_cross_fraction_error') r2_cross_fraction_error,
                            (analysis.output -> 'r2_cross_power_fraction') r2_cross_power_fraction,
                            (analysis.output -> 'signal_input_gc_diff_db') signal_input_gc_diff_db,
                            (analysis.output -> 'center_output_gc_diff_db') center_output_gc_diff_db,
                            (analysis.output -> 'herald_output_gc_diff_db') herald_output_gc_diff_db,
                            (analysis.output -> 'optimal_input_gc_diff_db') optimal_input_gc_diff_db,
                            (analysis.output -> 'signal_output_gc_diff_db') signal_output_gc_diff_db,
                            (analysis.output -> 'optimal_output_gc_diff_db') optimal_output_gc_diff_db,
                            (analysis.output -> 'center_average_total_power') center_average_total_power_dbm,
                            (analysis.output -> 'herald_average_total_power') herald_average_total_power_dbm,
                            (analysis.output -> 'signal_average_total_power') signal_average_total_power_dbm,
                            (analysis.output -> 'center_cross_fraction_error') center_cross_fraction_error,
                            (analysis.output -> 'center_cross_power_fraction') center_cross_power_fraction,
                            (analysis.output -> 'herald_cross_fraction_error') herald_cross_fraction_error,
                            (analysis.output -> 'herald_cross_power_fraction') herald_cross_power_fraction,
                            (analysis.output -> 'optimal_average_total_power') optimal_average_total_power_dbm,
                            (analysis.output -> 'signal_cross_fraction_error') signal_cross_fraction_error,
                            (analysis.output -> 'signal_cross_power_fraction') signal_cross_power_fraction,
                            (analysis.output -> 'optimal_cross_fraction_error') optimal_cross_fraction_error,
                            (analysis.output -> 'optimal_cross_power_fraction') optimal_cross_power_fraction,
                            -- Parameters (not found elsewhere in db)
                            (analysis.parameters -> 'num_samples') num_samples,
                            (analysis.parameters -> 'polyfit_degree') polyfit_degree,
                            (analysis.parameters -> 'noise_floor_dbm') noise_floor_dbm,
                            (analysis.parameters -> 'polyfit_window_nm') polyfit_window_nm,
                            (analysis.parameters -> 'center_wavelength_nm') center_wavelength_nm,
                            (analysis.parameters -> 'herald_wavelength_nm') herald_wavelength_nm,
                            (analysis.parameters -> 'signal_wavelength_nm') signal_wavelength_nm,
                            (analysis.parameters -> 'smooth_polyfit_degree') smooth_polyfit_degree,
                            (analysis.parameters -> 'smooth_rolling_window_nm') smooth_rolling_window_nm,
                            (analysis.parameters -> 'ideal_cross_split_fraction') ideal_cross_split_fraction
                        FROM analysis
                        WHERE analysis.function_name = 'standalone_splitter_2x2'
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
                        standalone_splitter_analysis.analysis_id,
                        standalone_splitter_analysis.analysis_timestamp,
                        standalone_splitter_analysis.analysis_function_name,
                        standalone_splitter_analysis.analysis_is_bad,
                        standalone_splitter_analysis.analysis_is_por,
                        standalone_splitter_analysis.analysis_is_latest,
                        standalone_splitter_analysis.analysis_trigger_model,
                        standalone_splitter_analysis.measurement_id,
                        CASE WHEN standalone_splitter_analysis.optimal_wavelength_nm = 'null' THEN NULL ELSE standalone_splitter_analysis.optimal_wavelength_nm::numeric END AS optimal_wavelength_nm,
                        CASE WHEN standalone_splitter_analysis.r2_crosstalk = 'null' THEN NULL ELSE standalone_splitter_analysis.r2_crosstalk::numeric END AS r2_crosstalk,
                        CASE WHEN standalone_splitter_analysis.center_crosstalk_db = 'null' THEN NULL ELSE standalone_splitter_analysis.center_crosstalk_db::numeric END AS center_crosstalk_db,
                        CASE WHEN standalone_splitter_analysis.herald_crosstalk_db = 'null' THEN NULL ELSE standalone_splitter_analysis.herald_crosstalk_db::numeric END AS herald_crosstalk_db,
                        CASE WHEN standalone_splitter_analysis.signal_crosstalk_db = 'null' THEN NULL ELSE standalone_splitter_analysis.signal_crosstalk_db::numeric END AS signal_crosstalk_db,
                        CASE WHEN standalone_splitter_analysis.optimal_crosstalk_db = 'null' THEN NULL ELSE standalone_splitter_analysis.optimal_crosstalk_db::numeric END AS optimal_crosstalk_db,
                        CASE WHEN standalone_splitter_analysis.r2_coupling_angle = 'null' THEN NULL ELSE standalone_splitter_analysis.r2_coupling_angle::numeric END AS r2_coupling_angle,
                        CASE WHEN standalone_splitter_analysis.center_coupling_angle_radians = 'null' THEN NULL ELSE standalone_splitter_analysis.center_coupling_angle_radians::numeric END AS center_coupling_angle_radians,
                        CASE WHEN standalone_splitter_analysis.herald_coupling_angle_radians = 'null' THEN NULL ELSE standalone_splitter_analysis.herald_coupling_angle_radians::numeric END AS herald_coupling_angle_radians,
                        CASE WHEN standalone_splitter_analysis.signal_coupling_angle_radians = 'null' THEN NULL ELSE standalone_splitter_analysis.signal_coupling_angle_radians::numeric END AS signal_coupling_angle_radians,
                        CASE WHEN standalone_splitter_analysis.optimal_coupling_angle_radians = 'null' THEN NULL ELSE standalone_splitter_analysis.optimal_coupling_angle_radians::numeric END AS optimal_coupling_angle_radians,
                        CASE WHEN standalone_splitter_analysis.r2_splitter_error = 'null' THEN NULL ELSE standalone_splitter_analysis.r2_splitter_error::numeric END AS r2_splitter_error,
                        CASE WHEN standalone_splitter_analysis.center_splitter_error_radians = 'null' THEN NULL ELSE standalone_splitter_analysis.center_splitter_error_radians::numeric END AS center_splitter_error_radians,
                        CASE WHEN standalone_splitter_analysis.herald_splitter_error_radians = 'null' THEN NULL ELSE standalone_splitter_analysis.herald_splitter_error_radians::numeric END AS herald_splitter_error_radians,
                        CASE WHEN standalone_splitter_analysis.signal_splitter_error_radians = 'null' THEN NULL ELSE standalone_splitter_analysis.signal_splitter_error_radians::numeric END AS signal_splitter_error_radians,
                        CASE WHEN standalone_splitter_analysis.optimal_splitter_error_radians = 'null' THEN NULL ELSE standalone_splitter_analysis.optimal_splitter_error_radians::numeric END AS optimal_splitter_error_radians,
                        CASE WHEN standalone_splitter_analysis.r2_input_gc_diff = 'null' THEN NULL ELSE standalone_splitter_analysis.r2_input_gc_diff::numeric END AS r2_input_gc_diff,
                        CASE WHEN standalone_splitter_analysis.center_input_gc_diff_db = 'null' THEN NULL ELSE standalone_splitter_analysis.center_input_gc_diff_db::numeric END AS center_input_gc_diff_db,
                        CASE WHEN standalone_splitter_analysis.herald_input_gc_diff_db = 'null' THEN NULL ELSE standalone_splitter_analysis.herald_input_gc_diff_db::numeric END AS herald_input_gc_diff_db,
                        CASE WHEN standalone_splitter_analysis.signal_input_gc_diff_db = 'null' THEN NULL ELSE standalone_splitter_analysis.signal_input_gc_diff_db::numeric END AS signal_input_gc_diff_db,
                        CASE WHEN standalone_splitter_analysis.optimal_input_gc_diff_db = 'null' THEN NULL ELSE standalone_splitter_analysis.optimal_input_gc_diff_db::numeric END AS optimal_input_gc_diff_db,
                        CASE WHEN standalone_splitter_analysis.r2_output_gc_diff = 'null' THEN NULL ELSE standalone_splitter_analysis.r2_output_gc_diff::numeric END AS r2_output_gc_diff,
                        CASE WHEN standalone_splitter_analysis.center_output_gc_diff_db = 'null' THEN NULL ELSE standalone_splitter_analysis.center_output_gc_diff_db::numeric END AS center_output_gc_diff_db,
                        CASE WHEN standalone_splitter_analysis.herald_output_gc_diff_db = 'null' THEN NULL ELSE standalone_splitter_analysis.herald_output_gc_diff_db::numeric END AS herald_output_gc_diff_db,
                        CASE WHEN standalone_splitter_analysis.signal_output_gc_diff_db = 'null' THEN NULL ELSE standalone_splitter_analysis.signal_output_gc_diff_db::numeric END AS signal_output_gc_diff_db,
                        CASE WHEN standalone_splitter_analysis.optimal_output_gc_diff_db = 'null' THEN NULL ELSE standalone_splitter_analysis.optimal_output_gc_diff_db::numeric END AS optimal_output_gc_diff_db,
                        CASE WHEN standalone_splitter_analysis.r2_average_total_power = 'null' THEN NULL ELSE standalone_splitter_analysis.r2_average_total_power::numeric END AS r2_average_total_power,
                        CASE WHEN standalone_splitter_analysis.center_average_total_power_dbm = 'null' THEN NULL ELSE standalone_splitter_analysis.center_average_total_power_dbm::numeric END AS center_average_total_power_dbm,
                        CASE WHEN standalone_splitter_analysis.herald_average_total_power_dbm = 'null' THEN NULL ELSE standalone_splitter_analysis.herald_average_total_power_dbm::numeric END AS herald_average_total_power_dbm,
                        CASE WHEN standalone_splitter_analysis.signal_average_total_power_dbm = 'null' THEN NULL ELSE standalone_splitter_analysis.signal_average_total_power_dbm::numeric END AS signal_average_total_power_dbm,
                        CASE WHEN standalone_splitter_analysis.optimal_average_total_power_dbm = 'null' THEN NULL ELSE standalone_splitter_analysis.optimal_average_total_power_dbm::numeric END AS optimal_average_total_power_dbm,
                        CASE WHEN standalone_splitter_analysis.r2_cross_fraction_error = 'null' THEN NULL ELSE standalone_splitter_analysis.r2_cross_fraction_error::numeric END AS r2_cross_fraction_error,
                        CASE WHEN standalone_splitter_analysis.center_cross_fraction_error = 'null' THEN NULL ELSE standalone_splitter_analysis.center_cross_fraction_error::numeric END AS center_cross_fraction_error,
                        CASE WHEN standalone_splitter_analysis.herald_cross_fraction_error = 'null' THEN NULL ELSE standalone_splitter_analysis.herald_cross_fraction_error::numeric END AS herald_cross_fraction_error,
                        CASE WHEN standalone_splitter_analysis.signal_cross_fraction_error = 'null' THEN NULL ELSE standalone_splitter_analysis.signal_cross_fraction_error::numeric END AS signal_cross_fraction_error,
                        CASE WHEN standalone_splitter_analysis.optimal_cross_fraction_error = 'null' THEN NULL ELSE standalone_splitter_analysis.optimal_cross_fraction_error::numeric END AS optimal_cross_fraction_error,
                        CASE WHEN standalone_splitter_analysis.r2_cross_power_fraction = 'null' THEN NULL ELSE standalone_splitter_analysis.r2_cross_power_fraction::numeric END AS r2_cross_power_fraction,
                        CASE WHEN standalone_splitter_analysis.center_cross_power_fraction = 'null' THEN NULL ELSE standalone_splitter_analysis.center_cross_power_fraction::numeric END AS center_cross_power_fraction,
                        CASE WHEN standalone_splitter_analysis.herald_cross_power_fraction = 'null' THEN NULL ELSE standalone_splitter_analysis.herald_cross_power_fraction::numeric END AS herald_cross_power_fraction,
                        CASE WHEN standalone_splitter_analysis.signal_cross_power_fraction = 'null' THEN NULL ELSE standalone_splitter_analysis.signal_cross_power_fraction::numeric END AS signal_cross_power_fraction,
                        CASE WHEN standalone_splitter_analysis.optimal_cross_power_fraction = 'null' THEN NULL ELSE standalone_splitter_analysis.optimal_cross_power_fraction::numeric END AS optimal_cross_power_fraction,
                        CASE WHEN standalone_splitter_analysis.num_samples = 'null' THEN NULL ELSE standalone_splitter_analysis.num_samples::integer END AS num_samples,
                        CASE WHEN standalone_splitter_analysis.polyfit_degree = 'null' THEN NULL ELSE standalone_splitter_analysis.polyfit_degree::integer END AS polyfit_degree,
                        CASE WHEN standalone_splitter_analysis.noise_floor_dbm = 'null' THEN NULL ELSE standalone_splitter_analysis.noise_floor_dbm::numeric END AS noise_floor_dbm,
                        CASE WHEN standalone_splitter_analysis.polyfit_window_nm = 'null' THEN NULL ELSE standalone_splitter_analysis.polyfit_window_nm::numeric END AS polyfit_window_nm,
                        CASE WHEN standalone_splitter_analysis.center_wavelength_nm = 'null' THEN NULL ELSE standalone_splitter_analysis.center_wavelength_nm::numeric END AS center_wavelength_nm,
                        CASE WHEN standalone_splitter_analysis.herald_wavelength_nm = 'null' THEN NULL ELSE standalone_splitter_analysis.herald_wavelength_nm::numeric END AS herald_wavelength_nm,
                        CASE WHEN standalone_splitter_analysis.signal_wavelength_nm = 'null' THEN NULL ELSE standalone_splitter_analysis.signal_wavelength_nm::numeric END AS signal_wavelength_nm,
                        CASE WHEN standalone_splitter_analysis.smooth_polyfit_degree = 'null' THEN NULL ELSE standalone_splitter_analysis.smooth_polyfit_degree::integer END AS smooth_polyfit_degree,
                        CASE WHEN standalone_splitter_analysis.smooth_rolling_window_nm = 'null' THEN NULL ELSE standalone_splitter_analysis.smooth_rolling_window_nm::numeric END AS smooth_rolling_window_nm,
                        CASE WHEN standalone_splitter_analysis.ideal_cross_split_fraction = 'null' THEN NULL ELSE standalone_splitter_analysis.ideal_cross_split_fraction::numeric END AS ideal_cross_split_fraction
                    FROM standalone_splitter_analysis
                    INNER JOIN measurement
                        ON standalone_splitter_analysis.measurement_id = measurement.id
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
                DROP VIEW public.analysis_standalone_splitter;
                """
            )
        )
