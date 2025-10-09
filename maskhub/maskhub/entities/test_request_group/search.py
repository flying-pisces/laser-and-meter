from maskhub import models
from maskhub.core import search
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request_group.extra_search_data import (
    group_completion_status,
)


class Search(search.Search):
    model = models.TestRequestGroup
    preview_template = "test_request_group/preview.html"
    placeholder = 'name: example testrequest.id=1567 meta["wafer_sequence"]=1'

    def load_extra_data(self, test_request_group):
        """Loads a little extra information"""
        ids = [t.id for t in test_request_group]
        return dict(
            group_completion_flag=group_completion_status(ids),
            test_request_status_enum=TestRequestStatus,
        )
