"""added field dependent loss cutback analysis view

Revision ID: e4922fe5341f
Revises: 6d182f58e475
Create Date: 2024-05-28 10:28:40.966131

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import (
    text,
    Column,
    DateTime,
    Float, Boolean,
    ForeignKey,
    ForeignKeyConstraint,
    INTEGER,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
)
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = 'e4922fe5341f'
down_revision = '6d182f58e475'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    if conn.dialect.name == 'postgresql':
        conn.execute(
            sa.text(
                """
                DROP VIEW IF EXISTS public.analysis_field_dependent_loss_cutback;
                CREATE VIEW public.analysis_field_dependent_loss_cutback AS(
                    WITH field_dependent_loss_cutback_analysis AS (
                        SELECT
                          -- Analysis context fields
                          analysis.id AS analysis_id,
                          analysis.timestamp AS analysis_timestamp,
                          analysis.function_name AS analysis_function_name,
                          analysis.is_bad AS analysis_is_bad,
                          analysis.is_por AS analysis_is_por,
                          analysis.is_latest AS analysis_is_latest,
                          'die' AS analysis_trigger_model,
                          CASE WHEN analysis.parameters -> 'device_group_id' = 'null' THEN NULL ELSE analysis.parameters ->> 'device_group_id' END AS analysis_device_group_name,
                          -- Outputs (not found elsewhere in db)
                          jsonb_array_elements(analysis.output -> 'setpoint_num') setpoint_num,
                          jsonb_array_elements(analysis.output -> 'current_A_2wire') current_A_2wire,
                          jsonb_array_elements(analysis.output -> 'voltage_V_4wire') voltage_V_4wire,
                          jsonb_array_elements(analysis.output -> 'voltage_V_source') voltage_V_source,
                          jsonb_array_elements(analysis.output -> 'wavelength_m') wavelength_m,
                          jsonb_array_elements(analysis.output -> 'fdl_conf_int') fdl_conf_int,
                          jsonb_array_elements(analysis.output -> 'fdl_dB_cm') fdl_db_cm,
                          jsonb_array_elements(analysis.output -> 'fdl_intercept') fdl_intercept,
                          jsonb_array_elements(analysis.output -> 'fdl_r2') fdl_r2,
                          jsonb_array_elements(analysis.output -> 'fdl_rmse') fdl_rmse,
                          jsonb_array_elements(analysis.output -> 'fdl_sigma') fdl_sigma,
                          analysis.output -> 'fdl_5V_signal_r2' fdl_5V_signal_r2,
                          analysis.output -> 'fdl_5V_signal_value' fdl_5V_signal_value,
                          analysis.output -> 'fdl_10V_signal_r2' fdl_10V_signal_r2,
                          analysis.output -> 'fdl_10V_signal_value' fdl_10V_signal_value,
                          analysis.output -> 'fdl_15V_signal_r2' fdl_15V_signal_r2,
                          analysis.output -> 'fdl_15V_signal_value' fdl_15V_signal_value,
                          analysis.output -> 'fdl_20V_signal_r2' fdl_20V_signal_r2,
                          analysis.output -> 'fdl_20V_signal_value' fdl_20V_signal_value,
                          analysis.output -> 'fdl_25V_signal_r2' fdl_25V_signal_r2,
                          analysis.output -> 'fdl_25V_signal_value' fdl_25V_signal_value,
                          analysis.output -> 'fdl_30V_signal_r2' fdl_30V_signal_r2,
                          analysis.output -> 'fdl_30V_signal_value' fdl_30V_signal_value,
                          -- Parameters (not found elsewhere in db)
                          analysis.parameters -> 'confidence_interval_percentage' confidence_interval_percentage,
                          analysis.parameters -> 'noise_floor_dBm' noise_floor_dbm,
                          analysis.parameters -> 'r2_threshold' r2_threshold,
                          analysis.parameters -> 'smooth_polyorder' smooth_polyorder,
                          analysis.parameters -> 'smooth_window_length' smooth_window_length
                        FROM analysis
                        WHERE analysis.function_name = 'field_dependent_loss_cutback'
                    )
                    SELECT DISTINCT
                      test_station.id AS test_station_id,
                      test_station.name AS test_station_name,
                      project.id AS project_id,
                      project.name AS project_name,
                      lot.id AS lot_id,
                      lot.name AS lot_name,
                      wafer.id AS wafer_id,
                      wafer.name AS wafer_name,
                      mask.id AS mask_id,
                      mask.name AS mask_name,
                      run.id AS run_id,
                      run.name AS run_name,
                      run.timestamp AS run_timestamp,
                      run.is_bad AS run_is_bad,
                      run.is_por AS run_is_por,
                      device_group.id AS device_group_id,
                      device_group.name AS device_group_name,
                      die.id AS die_id,
                      die.x AS die_x,
                      die.y AS die_y,
                      cell.meta ->> 'die_analysis_type' AS analysis_type,
                      field_dependent_loss_cutback_analysis.analysis_id,
                      field_dependent_loss_cutback_analysis.analysis_timestamp,
                      field_dependent_loss_cutback_analysis.analysis_function_name,
                      field_dependent_loss_cutback_analysis.analysis_is_bad,
                      field_dependent_loss_cutback_analysis.analysis_is_por,
                      field_dependent_loss_cutback_analysis.analysis_is_latest,
                      field_dependent_loss_cutback_analysis.analysis_trigger_model,
                      field_dependent_loss_cutback_analysis.analysis_device_group_name,
                      CASE WHEN field_dependent_loss_cutback_analysis.setpoint_num = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.setpoint_num::integer END AS setpoint_num,
                      CASE WHEN field_dependent_loss_cutback_analysis.current_A_2wire = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.current_A_2wire::integer END AS current_A_2wire,
                      CASE WHEN field_dependent_loss_cutback_analysis.voltage_V_4wire = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.voltage_V_4wire::integer END AS voltage_V_4wire,
                      CASE WHEN field_dependent_loss_cutback_analysis.voltage_V_source = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.voltage_V_source::integer END AS voltage_V_source,
                      CASE WHEN field_dependent_loss_cutback_analysis.wavelength_m = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.wavelength_m::numeric END AS wavelength_m,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_conf_int = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_conf_int::integer END AS fdl_conf_int,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_db_cm = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_db_cm::numeric END AS fdl_db_cm,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_intercept = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_intercept::numeric END AS fdl_intercept,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_r2 = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_r2::numeric END AS fdl_r2,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_rmse = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_rmse::numeric END AS fdl_rmse,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_sigma = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_sigma::numeric END AS fdl_sigma,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_5V_signal_r2 = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_5V_signal_r2::numeric END AS fdl_5V_signal_r2,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_5V_signal_value = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_5V_signal_value::numeric END AS fdl_5V_signal_value,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_10V_signal_r2 = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_10V_signal_r2::numeric END AS fdl_10V_signal_r2,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_10V_signal_value = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_10V_signal_value::numeric END AS fdl_10V_signal_value,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_15V_signal_r2 = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_15V_signal_r2::numeric END AS fdl_15V_signal_r2,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_15V_signal_value = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_15V_signal_value::numeric END AS fdl_15V_signal_value,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_20V_signal_r2 = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_20V_signal_r2::numeric END AS fdl_20V_signal_r2,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_20V_signal_value = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_20V_signal_value::numeric END AS fdl_20V_signal_value,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_25V_signal_r2 = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_25V_signal_r2::numeric END AS fdl_25V_signal_r2,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_25V_signal_value = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_25V_signal_value::numeric END AS fdl_25V_signal_value,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_30V_signal_r2 = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_30V_signal_r2::numeric END AS fdl_30V_signal_r2,
                      CASE WHEN field_dependent_loss_cutback_analysis.fdl_30V_signal_value = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.fdl_30V_signal_value::numeric END AS fdl_30V_signal_value,
                      CASE WHEN field_dependent_loss_cutback_analysis.confidence_interval_percentage = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.confidence_interval_percentage::numeric END AS confidence_interval_percentage,
                      CASE WHEN field_dependent_loss_cutback_analysis.noise_floor_dbm = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.noise_floor_dbm::numeric END AS noise_floor_dbm,
                      CASE WHEN field_dependent_loss_cutback_analysis.r2_threshold = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.r2_threshold::numeric END AS r2_threshold,
                      CASE WHEN field_dependent_loss_cutback_analysis.smooth_polyorder = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.smooth_polyorder::integer END AS smooth_polyorder,
                      CASE WHEN field_dependent_loss_cutback_analysis.smooth_window_length = 'null' THEN NULL ELSE field_dependent_loss_cutback_analysis.smooth_window_length::integer END AS smooth_window_length
                    FROM field_dependent_loss_cutback_analysis
                      JOIN measurement_analysis_association maa ON maa.analysis_id = field_dependent_loss_cutback_analysis.analysis_id
                      JOIN measurement ON measurement.id = maa.measurement_id
                      JOIN device ON measurement.device_id = device.id
                      JOIN cell ON device.cell_id = cell.id
                      JOIN die ON measurement.die_id = die.id
                      JOIN device_device_group_association dga ON device.id = dga.device_id
                      JOIN device_group ON dga.device_group_id = device_group.id
                      JOIN run ON measurement.run_id = run.id
                      JOIN mask ON cell.mask_id = mask.id
                      JOIN wafer ON die.wafer_id = wafer.id
                      JOIN lot ON wafer.lot_id = lot.id
                      JOIN project ON lot.project_id = project.id
                      JOIN test_station ON measurement.teststation_id = test_station.id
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
                DROP VIEW public.analysis_field_dependent_loss_cutback;
                """
            )
        )
