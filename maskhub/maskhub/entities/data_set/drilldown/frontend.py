from maskhub import models
from maskhub.core.frontend import cards, tabs
from maskhub.counting import get_cached
from maskhub.entities.data_set.drilldown.forms import DieDataSetStatus
from maskhub.entities.data_set.drilldown.queries import get_relevant_dataset_drilldowns
from sqlalchemy import func, select


class DatasetDrilldownCard(cards.Card):
    template = "data_set/drilldown/card.html"

    def load(self, dataset):
        results = []
        drilldowns = get_relevant_dataset_drilldowns(dataset).get("drilldowns", {})

        if drilldowns:
            die_id_to_drilldown = {d[2]: d for d in drilldowns}
            query = (
                select(
                    func.count(models.measurement_dataset_association.c.measurement_id),
                    models.measurement_dataset_association.c.die_id,
                    models.measurement_dataset_association.c.status,
                )
                .where(
                    models.measurement_dataset_association.c.die_id.in_(
                        die_id_to_drilldown
                    )
                )
                .where(
                    models.measurement_dataset_association.c.data_set_id == dataset.id
                )
                .group_by(
                    models.measurement_dataset_association.c.die_id,
                    models.measurement_dataset_association.c.status,
                )
                .distinct()
            )
            result = models.db.session.execute(query).fetchall()
            for row in result:
                drilldown = die_id_to_drilldown[row.die_id]
                results.append(
                    {
                        "drilldown": drilldown,
                        "status": row.status or DieDataSetStatus.measured.value,
                        "measurement_count": row.count,
                    }
                )
        return dict(results=results)


class DrillDownTab(tabs.Tab):
    title = "Drilldowns"
    name = "drilldowns"
    icon = "fa fa-search-minus"

    def get_cards(self):
        yield DatasetDrilldownCard()

    def count(self, dataset):
        return get_cached(models.DataSet, dataset.id, models.Die, None)
