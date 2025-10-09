from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    model = models.DataSet
    preview_template = "data_set/preview.html"
    placeholder = "e.g. name study.name: abc measurement.id: 4791725 run.id: 20888"
