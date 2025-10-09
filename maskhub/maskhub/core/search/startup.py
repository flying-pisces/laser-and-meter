from flask import request
from maskhub import models
from maskhub.analysis_functions.summarize import summarize
from maskhub.core import import_classes_from_folder_submodules, search
from maskhub.core.frontend.views.sql import download_as_csv
from maskhub.core.search import constructor
from sqlalchemy.orm import joinedload


class CellReferenceSearch(search.Search):
    """Search for cell references"""

    model = models.CellReference
    preview_template = "cellreference/preview.html"
    include_new_link = False
    default_filters = {str: models.Cell.name}
    placeholder = "e.g. ring reso meta.radius>20 mask:abc cell.name:def"


class HeuristicSearch(search.Search):
    """Search for heuristics"""

    model = models.Heuristic
    preview_template = "heuristic/preview.html"
    placeholder = "e.g. signal_strength success:false heuristicresult.id=null"


class HeuristicResultSearch(search.Search):
    """Search for heuristics results"""

    model = models.HeuristicResult
    include_new_link = False
    preview_template = "heuristicresult/preview.html"
    default_filters = {str: models.Heuristic.name}
    placeholder = "e.g. signal_strength device.id=123 cell.name:abc teststation:cm300"


class CloudJobSearch(search.Search):
    """Search for cloud jobs"""

    model = models.CloudJob
    extra_buttons = "cloudjob/buttons.html"
    include_new_link = False
    preview_template = "cloudjob/preview.html"
    placeholder = """e.g. analyze job_type: "App Storage" submitted_at>2023-01-01"""
    suggested_searches = {status.value: f"status:{status.name}" for status in models.CloudJobStatus}


class AnalysisSearch(search.Search):
    """Search for data analysis"""

    model = models.Analysis
    include_new_link = False
    preview_template = "analysis/preview.html"
    extra_buttons = "analysis/search_buttons.html"
    placeholder = """e.g. function_name="Total Power" parameters["center_wavelength_nm"]=1560"""
    suggested_searches = {
        "Good": "is_bad=false",
        "POR": "is_por=true",
        "Latest": "is_latest=true",
        "Flagged": "is_flagged=true",
    }

    def load_extra_data(self, items):
        measurements = {item.measurement_id: models.Measurement.query.get(item.measurement_id) for item in items if item}
        return dict(measurements=measurements)


class AnalysisSearchTableView(AnalysisSearch):
    table_template = "analysis/search_table_view_results.html"
    extra_buttons = "analysis/search_table_view_buttons.html"
    per_page = 500

    def bind(self, bp):
        bp.add_url_rule("/analysis/search_table_view", "analysis_search_table_view", self.view)
        bp.add_url_rule(
            "/analysis/search_table_view_download",
            "analysis_search_table_view_download",
            self.download,
        )

    def apply_loading_strategies(self, query):
        return query.options(joinedload(models.Analysis.measurements).undefer(models.Measurement.meta)).options(
            joinedload(models.Analysis.measurements).joinedload(models.Measurement.devices).joinedload(models.Device.cell)
        )

    def load_extra_data(self, analyses):
        summaries, all_summary_keys = summarize(analyses)
        return dict(all_summary_keys=all_summary_keys, summaries=summaries)

    def with_pagination(self, query):
        pagination = super().with_pagination(query)

        # The bootstrap table doesn't work with our pagination (yet)
        if pagination.pages > 1:
            raise constructor.QueryError(
                f"There were {pagination.total} results. Use standard Search until there are fewer than {self.per_page} results. "
            )

        return pagination

    def download(self):
        args = request.args
        options = self.parse_options(False, **args)
        query_with_metadata = self.query_with_metadata(options, None)
        query = query_with_metadata["query"]
        analyses = query.all()
        summaries, all_summary_keys = summarize(analyses)
        to_download = [
            {
                "timestamp": analysis.timestamp.isoformat(),
                "analysis_id": analysis.id,
                "function_name": analysis.function_name,
                **summaries[analysis.id],
            }
            for analysis in analyses
        ]
        return download_as_csv(to_download)


def init(bp):
    """Initialize against an app and Blueprint - ran on maskhub/core/frontend/startup.py"""
    engine = search.SearchEngine(bp.app, bp)
    import_classes_from_folder_submodules("maskhub/entities", "search.py", "Search")

    for subclass in search.Search.__subclasses__():
        engine.add_search(subclass)

        for subsubclass in subclass.__subclasses__():
            engine.add_search(subsubclass)
