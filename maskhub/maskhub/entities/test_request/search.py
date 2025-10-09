from maskhub import models
from maskhub.core.search import Search
from flask import current_app
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.configuration import is_npi


class Search(Search):
    """Search for wafermaps"""

    model = models.TestRequest
    preview_template = "test_request/preview.html"
    extra_buttons = "test_request/preview_buttons.html"
    include_new_link = True
    placeholder = "e.g. hulk project:hulk"
    default_filters = {
        str: models.Mask.name,
    }
    default = "status!=archived"
    suggested_searches = {status.value: f"status:{status.name}" for status in TestRequestStatus}

    def load_extra_data(self, testrequests):
        """Loads a little extra information for rendering statuses"""
        db_uri = current_app.config["SQLALCHEMY_DATABASE_URI"]

        if "postgresql" in db_uri:
            self.suggested_searches.update(
                {
                    "Missing Material": 'meta["form_data"]["material_details"]["lot_id"] = "" meta["form_data"]["material_details"]["wafer_id"] = "" meta["form_data"]["material_details"]["tracking_id"] = "" meta["form_data"]["wafers"] = null'  # noqa
                }
            )

        npi_requests = {testrequest.id: is_npi(testrequest) for testrequest in testrequests}

        return dict(
            test_request_status_enum=TestRequestStatus,
            npi_requests=npi_requests,
        )
