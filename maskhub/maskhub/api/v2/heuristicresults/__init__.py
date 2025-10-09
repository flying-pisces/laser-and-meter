from maskhub import models
from maskhub.core.api.v2 import crud
from maskhub.api.v2.heuristicresults import parsers, schemas


def init(api):
    crud.autocrud(
        api,
        models.HeuristicResult,
        "Heuristic Results",
        parsers.heuristicresult,
        schemas.HeuristicResult,
    )
