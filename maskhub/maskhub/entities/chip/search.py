from maskhub import models
from maskhub.core import search
from sqlalchemy import text


class Search(search.Search):
    model = models.Chip
    preview_template = "chip/preview.html"

    def load_extra_data(self, chips: list[models.Chip]) -> dict:
        return get_screening_analysis_mapping(self, chips)


def get_screening_analysis_mapping(obj, rows: list[models.Chip]) -> dict:
    try:
        if not rows:
            return dict(screening_analysis_mapping={})

        chips = {(row.die_id, row.subdie_id): row for row in rows}
        die_ids, subdie_ids = zip(*chips.keys()) if chips else ([], [])

        query = text(
            """
            SELECT *
            FROM chip_ranking
            WHERE die_id IN :die_ids
              OR subdie_id IN :subdie_ids
            """
        )
        result = models.db.session.execute(query, {"die_ids": die_ids, "subdie_ids": subdie_ids})
        analysis_mapping = {(row.die_id, row.subdie_id): (row.analysis_id, row.bin) for row in result.fetchall()}
        screening_analysis_mapping = {
            chip_obj.id: analysis_mapping.get((subdie_id, die_id), (None, None)) for (subdie_id, die_id), chip_obj in chips.items()
        }

    except Exception:
        screening_analysis_mapping = {}

    return dict(screening_analysis_mapping=screening_analysis_mapping)
