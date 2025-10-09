from maskhub import models
from maskhub.core.api.v2 import crud
from maskhub.api.v2.heuristics import parsers, schemas


def init(api):
    crud.autocrud(
        api, models.Heuristic, "Heuristics", parsers.heuristic, schemas.Heuristic
    )
