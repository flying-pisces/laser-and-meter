"""Added resistor IV view

Revision ID: f944696c58b0
Revises: 9138375901d8
Create Date: 2024-01-10 15:58:16.034484

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f944696c58b0'
down_revision = '9138375901d8'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    if conn.dialect.name == 'postgresql':
        conn.execute(
            sa.text(
                """
                DROP VIEW IF EXISTS public.analysis_resistorIV;
                CREATE VIEW public.analysis_resistorIV AS (
                    WITH resistorIV_analysis AS (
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
                            (analysis.output ->> 'iv_applied_unit') iv_applied_unit,
                            (analysis.output ->> 'iv_measured_unit') iv_measured_unit, 
                            (analysis.output -> 'resistance') resistance,
                            (analysis.output -> 'r_squared') r_squared,
                            (analysis.output -> 'dr_dp') dr_dp,
                            (analysis.output -> 'dr_dp_r_squared') dr_dp_r_squared,
                            (analysis.output -> 'resistance_zero_bias') resistance_zero_bias,
                            (analysis.output -> 'r_squared_zero_bias') r_squared_zero_bias,
                            (analysis.output -> 'dr_dp_zero_bias') dr_dp_zero_bias,
                            (analysis.output -> 'dr_dp_r_squared_zero_bias') dr_dp_r_squared_zero_bias,
                            -- Parameters
                            (analysis.output -> 'n_zero_bias') n_zero_bias
                        FROM analysis
                        WHERE analysis.function_name = 'resistorIV'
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
                        die.x die_x,
                        die.y die_y,
                        device.id device_id,
                        device.x device_x,
                        device.y device_y,
                        cell.name device_name,
                        measurement.type measurement_type,
                        measurement.is_bad measurement_is_bad,
                        measurement.is_por measurement_is_por,
                        cell.meta ->> 'measurement_analysis_type' analysis_type, -- convert to text | need for cross-tapeout
                        resistorIV_analysis.analysis_id,
                        resistorIV_analysis.analysis_timestamp,
                        resistorIV_analysis.analysis_function_name,
                        resistorIV_analysis.analysis_is_bad,
                        resistorIV_analysis.analysis_is_por,
                        resistorIV_analysis.analysis_is_latest,
                        resistorIV_analysis.analysis_trigger_model,
                        resistorIV_analysis.measurement_id,
                        -- Outputs (not found elsewhere in db)
                        CASE WHEN resistorIV_analysis.iv_applied_unit = 'null' THEN NULL ELSE resistorIV_analysis.iv_applied_unit::text END AS iv_applied_unit,
                        CASE WHEN resistorIV_analysis.iv_measured_unit = 'null' THEN NULL ELSE resistorIV_analysis.iv_measured_unit::text END AS iv_measured_unit, 
                        CASE WHEN resistorIV_analysis.resistance = 'null' THEN NULL ELSE resistorIV_analysis.resistance::numeric END AS resistance,
                        CASE WHEN resistorIV_analysis.r_squared = 'null' THEN NULL ELSE resistorIV_analysis.r_squared::numeric END AS r_squared,
                        CASE WHEN resistorIV_analysis.dr_dp = 'null' THEN NULL ELSE resistorIV_analysis.dr_dp::numeric END AS dr_dp,
                        CASE WHEN resistorIV_analysis.dr_dp_r_squared = 'null' THEN NULL ELSE resistorIV_analysis.dr_dp_r_squared::numeric END AS dr_dp_r_squared,
                        CASE WHEN resistorIV_analysis.resistance_zero_bias = 'null' THEN NULL ELSE resistorIV_analysis.resistance_zero_bias::numeric END AS resistance_zero_bias,
                        CASE WHEN resistorIV_analysis.r_squared_zero_bias = 'null' THEN NULL ELSE resistorIV_analysis.r_squared_zero_bias::numeric END AS r_squared_zero_bias,
                        CASE WHEN resistorIV_analysis.dr_dp_zero_bias = 'null' THEN NULL ELSE resistorIV_analysis.dr_dp_zero_bias::numeric END AS dr_dp_zero_bias,
                                            CASE WHEN resistorIV_analysis.dr_dp_r_squared_zero_bias = 'null' THEN NULL ELSE resistorIV_analysis.dr_dp_r_squared_zero_bias::numeric END AS dr_dp_r_squared_zero_bias,
                        CASE WHEN resistorIV_analysis.n_zero_bias = 'null' THEN NULL ELSE resistorIV_analysis.n_zero_bias::numeric END AS n_zero_bias
                    FROM resistorIV_analysis
                    INNER JOIN measurement
                        ON resistorIV_analysis.measurement_id = measurement.id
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
    # ### end Alembic commands ###


def downgrade():
    # ### commands auto generated by Alembic - please adjust! ###
    conn = op.get_bind()
    if conn.dialect.name == 'postgresql':
        conn.execute(
            sa.text(
                """
                DROP VIEW public.analysis_resistorIV;
                """
            )
        )
    # ### end Alembic commands ###
