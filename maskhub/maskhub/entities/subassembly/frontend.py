from flask import flash, redirect, url_for
from sqlalchemy.orm import load_only
from maskhub import models
from maskhub.analysis_functions.utils.queries import get_latest_por_analyses_for_subassembly_id
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.chip.search import get_screening_analysis_mapping
from maskhub.entities.run.extra_search_data import get_measurement_info
from maskhub.entities.subassembly.search import get_workflow_step_mapping
from maskhub.entities.subassembly.mes_queries import (
    get_subassemblies_and_chips_in_hierarchy,
)
from maskhub.entities.subassembly.planning_board import get_planning_view, download_aggregated_view_report
from maskhub.entities.subassembly_test_request.search import load_total_subassemblies
from maskhub.mes.queries import execute_mes_query, container_all_details_query


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_url_rule(
            "/subassemblies/<int:subassembly_id>/update_passed_specs_status/<string:status>",
            endpoint="subassembly_update_passed_specs_status",
            view_func=update_subassembly_passed_specs_status,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblies/get_planning_view",
            endpoint="subassembly_get_planning_view",
            view_func=get_planning_view,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/subassemblies/download_aggregated_view_report",
            endpoint="subassembly_download_aggregated_view_report",
            view_func=download_aggregated_view_report,
            methods=["GET"],
        )
        bp.add_crud_class(SubassemblyCrud)


class ChipsScrollCard(cards.InfiniteScrollCard):
    def query(self, subassembly):
        subassembly_chips_mh = models.Chip.query.filter(models.Chip.subassembly_id == subassembly.id)
        subassembly_chips_mes = get_objects_in_mes_subassembly_hierarchy(subassembly, "chip_serial_number", models.Chip.model_name)
        return subassembly_chips_mh.union(subassembly_chips_mes)

    def load_extra_data(self, chip, rows):
        return get_screening_analysis_mapping(chip, rows)


class ChipsTab(tabs.InfiniteScrollTab):
    target_model = models.Chip

    def get_cards(self):
        yield ChipsScrollCard(target_model=self.target_model)

    def count(self, subassembly):
        subassembly_chips_mh = models.Chip.query.filter(models.Chip.subassembly_id == subassembly.id)
        subassembly_chips_mes = get_objects_in_mes_subassembly_hierarchy(subassembly, "chip_serial_number", models.Chip.model_name)
        return subassembly_chips_mh.union(subassembly_chips_mes).count()


class SubassembliesScrollCard(cards.InfiniteScrollCard):
    def query(self, subassembly):
        return get_objects_in_mes_subassembly_hierarchy(subassembly, "subassembly", models.Subassembly.model_name)

    def load_extra_data(self, subassembly, rows):
        return get_workflow_step_mapping(subassembly, rows)


class SubassembliesTab(tabs.InfiniteScrollTab):
    target_model = models.Subassembly

    def get_cards(self):
        yield SubassembliesScrollCard(target_model=self.target_model)

    def count(self, subassembly):
        return get_objects_in_mes_subassembly_hierarchy(subassembly, "subassembly", self.target_model.model_name).count()  # noqa


class SpecLimitResultScrollCard(cards.InfiniteScrollCard):
    name = "Build Spec Results"

    def query(self, subassembly):
        return get_spec_limit_results_query(subassembly)


class SpecLimitResultScrollTab(tabs.InfiniteScrollTab):
    target_model = models.SpecLimitResult

    def get_cards(self):
        yield SpecLimitResultScrollCard(target_model=self.target_model)

    def count(self, subassembly):
        return get_spec_limit_results_query(subassembly).count()


class AnalysesScrollCard(cards.InfiniteScrollCard):
    name = "Build Analyses"

    def query(self, subassembly):
        return get_latest_por_analyses_for_subassembly_id(subassembly.id)


class AnalysesTab(tabs.InfiniteScrollTab):
    target_model = models.Analysis

    def get_cards(self):
        yield AnalysesScrollCard(target_model=self.target_model)

    def count(self, subassembly):
        return get_latest_por_analyses_for_subassembly_id(subassembly.id).count()


class SubassemblyCrud(crud.Crud):
    model = models.Subassembly
    downloadable = False
    extra_buttons = "subassembly/extra_buttons.html"

    def get_tabs(self):
        """Generates all the tabs"""
        yield SubassemblyOverviewTab()
        yield tabs.InfiniteScrollTab(models.Run, extra_data=get_measurement_info)
        yield tabs.InfiniteScrollTab(models.Measurement)
        yield ChipsTab()
        yield SubassembliesTab()
        yield tabs.InfiniteScrollTab(models.OpticalPath, row_template="optical_path/preview.html")
        yield AnalysesTab()
        yield SpecLimitResultScrollTab()


class SubassemblyOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card(template="subassembly/specs_alert.html")
        yield SubassemblyMarkdownCard()
        yield cards.Card(template="subassembly/display_mes_carriers.html", load=self.display_mes_details)
        yield cards.Card(template="subassembly/overview.html")
        yield cards.InfiniteScrollCard(
            models.SubassemblyTestRequest, row_template="subassembly_test_request/preview.html", extra_data=load_total_subassemblies
        )

    def display_mes_details(self, subassembly: models.Subassembly):
        subassembly = models.Subassembly.query.get_or_404(subassembly.id)
        subassembly_names = [subassembly.container_name]
        container_id_carrier_dic = _get_subassembly_all_details_from_mes(subassembly_names, container_all_details_query())
        non_carrier_containers = [sa for sa in subassembly_names if sa not in container_id_carrier_dic] if container_id_carrier_dic else []

        return dict(
            container_details_dic=container_id_carrier_dic,
            non_carrier_containers=non_carrier_containers,
            unique_container_ids=subassembly_names,
        )


class SubassemblyMarkdownCard(cards.MarkdownCard):
    title = "Purpose"


def update_subassembly_passed_specs_status(subassembly_id: int, status: str):
    subassembly = models.Subassembly.query.get_or_404(subassembly_id)
    if status.lower() == "true":
        status = True
    elif status.lower() == "false":
        status = False
    else:
        status = None
    subassembly.passed_specs_status = status
    models.db.session.add(subassembly)
    models.db.session.commit()
    flash(f"Set passed_spec_status on subassembly #{subassembly_id} to {status}.")
    return redirect(url_for("frontend.subassembly", subassembly_id=subassembly_id))


def get_objects_in_mes_subassembly_hierarchy(subassembly: models.Subassembly, key: str, model_name: str) -> list:
    model = models.lookup(model_name)
    mapping = get_subassemblies_and_chips_in_hierarchy(subassembly.container_name)
    if mapping:
        objects = set(r[key] for r in mapping)
        return model.query.filter(model.name.in_(objects))
    return model.query.filter(False)


def get_spec_limit_results_query(subassembly):
    analysis_ids = [a.id for a in get_latest_por_analyses_for_subassembly_id(subassembly.id).options(load_only(models.Analysis.id)).all()]
    return models.SpecLimitResult.query.filter(models.SpecLimitResult.analysis_id.in_(analysis_ids))


def _get_subassembly_all_details_from_mes(ids: set[str], query: str) -> dict[str, str]:
    results = execute_mes_query(query, (tuple(ids),))
    if not results:
        return None
    results = {
        result["ContainerName"].strip(): tuple(value for key, value in result.items() if key != "ContainerName") for result in results
    }
    return results
