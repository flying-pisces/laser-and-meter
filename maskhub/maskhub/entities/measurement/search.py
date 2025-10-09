from maskhub import (
    heuristics,
    models
)
from maskhub.analysis_functions import get_maaf_measurement_table
from maskhub.core.search import Search


class Search(Search):

    model = models.Measurement
    preview_template = "measurement/preview.html"
    order_by = models.Measurement, "timestamp", True
    include_new_link = False
    default_filters = {str: models.Cell.name}
    placeholder = 'e.g. ring res !double type=spectrum cell.meta["gap"]>0.05 \
project:hulk run:12 timestamp>2022-01-01 wafer.id=123'
    extra_buttons = "measurement/preview_buttons.html"

    def load_extra_data(self, items):
        """Loads a little extra information for rendering measurements"""
        return dict(
            heuristic_table=heuristics.get_heuristic_table(),
            maaf_table=get_maaf_measurement_table(items),
        )
