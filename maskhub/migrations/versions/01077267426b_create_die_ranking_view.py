"""create_die_ranking_view

Revision ID: 01077267426b
Revises: 801ce90d37c3
Create Date: 2024-07-22 13:01:00.685565

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import (
    text,
    Column,
    DateTime,
    Float,
    Boolean,
    ForeignKey,
    ForeignKeyConstraint,
    INTEGER,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
)


# revision identifiers, used by Alembic.
revision = "01077267426b"
down_revision = "801ce90d37c3"
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        conn.execute(
            sa.text(
                """
                DROP VIEW IF EXISTS public.chip_ranking;
                CREATE VIEW public.chip_ranking AS (
                  WITH latest_por_per_wafer_id_subdie_analysis AS (
                    SELECT
                      analysis.wafer_id wafer_id,
                      MAX(analysis.id) analysis_id
                    FROM analysis
                    WHERE analysis.subdie_id IS NOT NULL
                      AND analysis.is_bad = FALSE
                      AND analysis.is_por = TRUE
                    GROUP BY analysis.wafer_id
                  ), relevant_analyses AS (
                    SELECT
                      analysis.id,
                      analysis.wafer_id,
                      analysis.subdie_id,
                      analysis.is_por,
                      jsonb_array_elements(CASE WHEN analysis.output -> 'df' -> 'ranking_overall' = 'null' THEN NULL ELSE analysis.output -> 'df' -> 'ranking_overall' END) ranking,
                      jsonb_array_elements(CASE WHEN analysis.output -> 'df' -> 'bin' = 'null' THEN NULL ELSE analysis.output -> 'df' -> 'bin' END) bin,
                      jsonb_array_elements(CASE WHEN analysis.output -> 'df' -> 'die_x' = 'null' THEN NULL ELSE analysis.output -> 'df' -> 'die_x' END) die_x,
                      jsonb_array_elements(CASE WHEN analysis.output -> 'df' -> 'die_y' = 'null' THEN NULL ELSE analysis.output -> 'df' -> 'die_y' END) die_y
                    FROM analysis
                    LEFT JOIN latest_por_per_wafer_id_subdie_analysis
                      ON analysis.id = latest_por_per_wafer_id_subdie_analysis.analysis_id
                    WHERE analysis.is_bad = FALSE
                      AND (
                        latest_por_per_wafer_id_subdie_analysis.analysis_id IS NOT NULL
                          OR (
                            analysis.is_latest = TRUE
                            AND analysis.is_por = FALSE
                            AND analysis.wafer_id NOT IN (SELECT wafer_id FROM latest_por_per_wafer_id_subdie_analysis)
                          )
                        )
                      AND analysis.subdie_id IS NOT NULL
                    )
                    SELECT DISTINCT
                      project.id as project_id,
                      project.name as project_name,
                      mask.id as mask_id,
                      mask.name as mask_name,
                      subdie.id as subdie_id,
                      subdie.name as subdie_name,
                      subdie.mes_id as subdie_mes_id,
                      lot.id as lot_id,
                      lot.name as vendor_lot_name,
                      wafer.id as wafer_id,
                      wafer.name as wafer_name,
                      die.id as die_id,
                      die.x as die_x,
                      die.y as die_y,
                      relevant_analyses.id as analysis_id,
                      CASE WHEN relevant_analyses.ranking = 'null' THEN NULL ELSE relevant_analyses.ranking::integer END AS ranking,
                      CASE WHEN relevant_analyses.bin = 'null' THEN NULL ELSE relevant_analyses.bin::text END AS bin,
                      CASE
                        WHEN relevant_analyses.bin = '"A"' THEN TRUE 
                        ELSE FALSE END AS passed_specs,
                      relevant_analyses.is_por as reviewed_by_engineering
                    FROM relevant_analyses
                    INNER JOIN die
                      ON relevant_analyses.wafer_id = die.wafer_id AND relevant_analyses.die_x::integer = die.x AND relevant_analyses.die_y::integer = die.y
                    INNER JOIN wafer
                      ON relevant_analyses.wafer_id = wafer.id
                    INNER JOIN lot
                      ON wafer.lot_id = lot.id
                    INNER JOIN subdie
                      ON relevant_analyses.subdie_id = subdie.id
                    INNER JOIN mask
                      ON subdie.mask_id = mask.id
                    INNER JOIN project
                      ON mask.project_id = project.id
                );
                """
            )
        )


def downgrade():
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        conn.execute(
            sa.text(
                """
                DROP VIEW public.chip_ranking;
                """
            )
        )
