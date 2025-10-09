from flask import flash, redirect
from maskhub import models
from maskhub.core.aws import get_cloud_logs_for_cloudjob
from maskhub.core.frontend import cards, crud, tabs
from maskhub.jobs import trigger_dummy_job


def init(bp):
    bp.add_url_rule(
        "/cloudjobs/trigger_dummy_job",
        endpoint="cloudjob_trigger_dummy_job",
        view_func=trigger_dummy_job_and_redirect,
    )
    bp.add_crud_class(CloudJob)


def trigger_dummy_job_and_redirect():
    trigger_dummy_job()
    flash("Succesfully triggered dummy job!")

    return redirect("/cloudjob/search")


class ExceptionTab(tabs.BasicTab):
    name = "exception"
    title = "Exception"
    icon = "fas fa-times-circle"

    def get_cards(self):
        yield cards.Card(template="cloudjob/exception.html")


class LogsCard(cards.Card):
    template = "cloudjob/logs.html"

    def load(self, cloudjob):
        job_context_meta = cloudjob.context_meta

        if not job_context_meta:
            return dict(logs=None)

        logs = get_cloud_logs_for_cloudjob(cloudjob)
        return dict(logs=logs)


class LogsTab(tabs.BasicTab):
    name = "logs"
    title = "Logs"
    icon = "fas fa-list"

    def get_cards(self):
        yield LogsCard()


class CloudJob(crud.Crud):
    model = models.CloudJob

    def get_tabs(self):
        yield tabs.OverviewTab(templates=["cloudjob/view.html"])
        yield ExceptionTab()
        yield LogsTab()
