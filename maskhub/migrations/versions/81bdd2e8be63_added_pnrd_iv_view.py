"""Added pnrd iv view

Revision ID: 81bdd2e8be63
Revises: d06b57cd08e0
Create Date: 2024-01-12 23:22:52.933709

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '81bdd2e8be63'
down_revision = 'd06b57cd08e0'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    if conn.dialect.name == 'postgresql':
        conn.execute(
            sa.text(
                """
                DROP VIEW IF EXISTS public.analysis_pnrd_iv;
                CREATE VIEW public.analysis_pnrd_iv AS (
                    WITH pnrd_iv_analysis AS (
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
                            CASE WHEN analysis.output -> 'current_latch_A' != 'null' THEN analysis.output -> 'current_latch_A' ELSE analysis.output -> 'latching_current' END AS current_latch_A,
                            CASE WHEN analysis.output -> 'current_switch_A' != 'null' THEN analysis.output -> 'current_switch_A' ELSE analysis.output -> 'switching_current' END AS current_switch_A,
                            CASE WHEN analysis.output -> 'current_hotspot_A' != 'null' THEN analysis.output -> 'current_hotspot_A' ELSE analysis.output -> 'hotspot_current' END AS current_hotspot_A,
                            CASE WHEN analysis.output -> 'resistance_sc_ohm' != 'null' THEN analysis.output -> 'resistance_sc_ohm' ELSE analysis.output -> 'superconducting_resistance' END AS resistance_sc_ohm,
                            CASE WHEN analysis.output -> 'resistance_sc_ohm_rsquared' != 'null' THEN analysis.output -> 'resistance_sc_ohm_rsquared' ELSE analysis.output -> 'superconducting_resistance_rsquared' END AS resistance_sc_ohm_rsquared,
                            analysis.output -> 'resistance_sc_rel_err' resistance_sc_rel_err,
                            CASE WHEN analysis.output -> 'resistance_switching_ohm' != 'null' THEN analysis.output -> 'resistance_switching_ohm' ELSE analysis.output -> 'switching_resistance' END AS resistance_switching_ohm,
                            CASE WHEN analysis.output -> 'resistance_bounded_sc_ohm' != 'null' THEN analysis.output -> 'resistance_bounded_sc_ohm' ELSE analysis.output -> 'bounded_sc_resistance' END AS resistance_bounded_sc_ohm,
                            analysis.output -> 'resistance_bounded_sc_ohm_rsquared' resistance_bounded_sc_ohm_rsquared,
                            -- Parameters
                            analysis.output -> 'switching_voltage_bound' switching_voltage_bound,
                            analysis.output -> 'sc_branch_current_fit_limit' sc_branch_current_fit_limit,
                            analysis.output -> 'low_r_branch_split_percentile' low_r_branch_split_percentile,
                            analysis.output -> 'normal_branch_split_percentile' normal_branch_split_percentile,
                            analysis.output -> 'resistance_test_points_A' resistance_test_points_A,
                            analysis.output -> 'hotspot_exclusion_multiplier' hotspot_exclusion_multiplier
                        FROM analysis
                        WHERE analysis.function_name = 'pnrd_iv'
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
                        pnrd_iv_analysis.analysis_id,
                        pnrd_iv_analysis.analysis_timestamp,
                        pnrd_iv_analysis.analysis_function_name,
                        pnrd_iv_analysis.analysis_is_bad,
                        pnrd_iv_analysis.analysis_is_por,
                        pnrd_iv_analysis.analysis_is_latest,
                        pnrd_iv_analysis.analysis_trigger_model,
                        pnrd_iv_analysis.measurement_id,
                        CASE WHEN pnrd_iv_analysis.current_latch_A = 'null' THEN NULL ELSE pnrd_iv_analysis.current_latch_A::numeric END AS current_latch_A,
                        CASE WHEN pnrd_iv_analysis.current_switch_A = 'null' THEN NULL ELSE pnrd_iv_analysis.current_switch_A::numeric END AS current_switch_A,
                        CASE WHEN pnrd_iv_analysis.current_hotspot_A = 'null' THEN NULL ELSE pnrd_iv_analysis.current_hotspot_A::numeric END AS current_hotspot_A,
                        CASE WHEN pnrd_iv_analysis.resistance_sc_ohm = 'null' THEN NULL ELSE pnrd_iv_analysis.resistance_sc_ohm::numeric END AS resistance_sc_ohm,
                        CASE WHEN pnrd_iv_analysis.resistance_sc_rel_err = 'null' THEN NULL ELSE pnrd_iv_analysis.resistance_sc_rel_err::numeric END AS resistance_sc_rel_err,
                        CASE WHEN pnrd_iv_analysis.resistance_switching_ohm = 'null' THEN NULL ELSE pnrd_iv_analysis.resistance_switching_ohm::numeric END AS resistance_switching_ohm,
                        CASE WHEN pnrd_iv_analysis.resistance_bounded_sc_ohm = 'null' THEN NULL ELSE pnrd_iv_analysis.resistance_bounded_sc_ohm::numeric END AS resistance_bounded_sc_ohm,
                        CASE WHEN pnrd_iv_analysis.resistance_sc_ohm_rsquared = 'null' THEN NULL ELSE pnrd_iv_analysis.resistance_sc_ohm_rsquared::numeric END AS resistance_sc_ohm_rsquared,
                                            CASE WHEN pnrd_iv_analysis.resistance_bounded_sc_ohm_rsquared = 'null' THEN NULL ELSE pnrd_iv_analysis.resistance_bounded_sc_ohm_rsquared::numeric END AS resistance_bounded_sc_ohm_rsquared,
                        CASE WHEN pnrd_iv_analysis.switching_voltage_bound = 'null' THEN NULL ELSE pnrd_iv_analysis.switching_voltage_bound::numeric END AS switching_voltage_bound,
                        CASE WHEN pnrd_iv_analysis.sc_branch_current_fit_limit = 'null' THEN NULL ELSE pnrd_iv_analysis.sc_branch_current_fit_limit::numeric END AS sc_branch_current_fit_limit,
                        CASE WHEN pnrd_iv_analysis.low_r_branch_split_percentile = 'null' THEN NULL ELSE pnrd_iv_analysis.low_r_branch_split_percentile::numeric END AS low_r_branch_split_percentile,
                        CASE WHEN pnrd_iv_analysis.normal_branch_split_percentile = 'null' THEN NULL ELSE pnrd_iv_analysis.normal_branch_split_percentile::numeric END AS normal_branch_split_percentile,
                        CASE WHEN pnrd_iv_analysis.resistance_test_points_A = 'null' THEN NULL ELSE pnrd_iv_analysis.resistance_test_points_A::numeric END AS resistance_test_points_A,
                        CASE WHEN pnrd_iv_analysis.hotspot_exclusion_multiplier = 'null' THEN NULL ELSE pnrd_iv_analysis.hotspot_exclusion_multiplier::numeric END AS hotspot_exclusion_multiplier
                    FROM pnrd_iv_analysis
                    INNER JOIN measurement
                        ON pnrd_iv_analysis.measurement_id = measurement.id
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
                DROP VIEW public.analysis_pnrd_iv;
                """
            )
        )
