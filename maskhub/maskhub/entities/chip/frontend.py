from flask import flash, redirect, request, url_for

from maskhub import models
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.chip.crud import create_chip, edit_chip
from maskhub.entities.chip.search import get_screening_analysis_mapping
from maskhub.mes.queries import execute_mes_query, container_all_details_query


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(ChipCrud)


class ChipCrud(crud.Crud):
    model = models.Chip
    downloadable = False

    def create_populated_object(self, form):
        chip = create_chip()
        return chip

    def get_tabs(self):
        """Generates all the tabs"""
        yield ChipOverviewTab()
        yield tabs.BasicTab("metadata", "Metadata", icon="fas fa-tags")
        yield ChipEditTab()
        yield tabs.DeleteTab()


class ChipEditTab(tabs.EditTab):
    def get_cards(self):
        yield ChipEditCard(form=self.form)


class ChipEditCard(cards.EditCard):
    def action(self, chip, form, *args, **kwargs):
        try:
            edit_chip(chip.id)
        except Exception as e:
            models.db.session.rollback()
            flash(f"Failed updating chip: {str(e)}", category="warning")
            return redirect(request.referrer)

        return redirect(url_for("frontend.chip", chip_id=chip.id))


class ChipOverviewTab(tabs.OverviewTab):
    """Overview tab"""

    def get_cards(self):
        """Get all the cards"""
        yield cards.Card(template="crud/change_info.html")
        yield cards.Card(template="chip/info.html", load=self.display_mes_details)
        yield ScreeningAnalysisCard()

    def display_mes_details(self, chip: models.Chip):
        chip = models.Chip.query.get_or_404(chip.id)
        chip_names = [chip.name]
        container_id_carrier_dic = _get_chip_all_details_from_mes(chip_names, container_all_details_query())
        non_carrier_containers = [c for c in chip_names if c not in container_id_carrier_dic] if container_id_carrier_dic else []

        return dict(
            container_details_dic=container_id_carrier_dic,
            non_carrier_containers=non_carrier_containers,
            unique_container_ids=chip_names,
        )


class ScreeningAnalysisCard(cards.Card):
    template = "chip/ranking_analysis_info.html"

    def load(self, chip: models.Chip):
        return get_screening_analysis_mapping(self, [chip])


def _get_chip_all_details_from_mes(ids: set[str], query: str) -> dict[str, str]:
    results = execute_mes_query(query, (tuple(ids),))
    if not results:
        return None
    results = {
        result["ContainerName"].strip(): tuple(value for key, value in result.items() if key != "ContainerName") for result in results
    }
    return results
