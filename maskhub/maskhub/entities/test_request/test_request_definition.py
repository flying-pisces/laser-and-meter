import json
from dataclasses import dataclass
from math import floor, ceil
from typing import NamedTuple, Optional

from PIL import Image
from botocore.exceptions import ClientError
from wtforms import ValidationError

from maskhub import models
from maskhub.models import Testsite, Mask
from maskhub.storage import get_wafer_map


@dataclass
class TestSubtype:
    test_subtype: str


@dataclass
class TestDefinition:
    test_type: str
    test_subtypes: list[str]


@dataclass
class TestGoals:
    test_goal: str


class Die(NamedTuple):
    x: int
    y: int


class MesDie(NamedTuple):
    x: int
    y: int
    mes_id: int

    def to_dict(self):
        return {"x": self.x, "y": self.y, "mes_id": self.mes_id}


class DieOffset(NamedTuple):
    x: float
    y: float

    def to_dict(self):
        return {"x": self.x, "y": self.y}

    def rounded(self) -> Die:
        return Die(self.round(self.x), self.round(self.y))

    @staticmethod
    def round(value):
        if value < 0:
            return ceil(value)

        return floor(value)


@dataclass
class DieSelection:
    name: str
    value: list[Die]

    def to_ui_dict(self):
        json_values = [
            {"x": coord[0], "y": coord[1], "selected": True} for coord in self.value
        ]
        return {"key": self.name, "value": json_values}

    @staticmethod
    def from_ui_dict(ui_dict):
        return DieSelection(
            name=ui_dict["key"],
            value=[Die(x=die["x"], y=die["y"]) for die in ui_dict["value"]],
        )

    @property
    def description(self):
        return str([tuple(die) for die in self.value])


@dataclass
class CountDieSelection:
    count: int

    @property
    def name(self):
        return f"{self.count} Dies"

    @property
    def value(self):
        max_x = 4

        return [MesDie(x=i % max_x, y=i // max_x, mes_id=i) for i in range(self.count)]

    @property
    def description(self):
        return str([(die.x, die.y) for die in self.value])


def get_die_selection(die_data):
    if "die_count" in die_data:
        return CountDieSelection(count=die_data["die_count"])

    return DieSelection.from_ui_dict(json.loads(die_data["die_selection"]))


def get_die_selection_for_request_view(die_data):
    if "die_count" in die_data:
        die_count = CountDieSelection(count=die_data["die_count"])
        return f"{die_count.name}: {die_count.description}"
    die_selection = DieSelection.from_ui_dict(
        json.loads(die_data["die_selection"])
    ).value
    out_dies = []
    for die in die_selection:
        out_dies.append((die.x, die.y))
    return out_dies


@dataclass
class WaferShape:
    die_size: DieOffset
    die_offset: DieOffset
    dies: list[MesDie]

    @staticmethod
    def from_testsite(testsite: Testsite):
        if testsite.wafer_dies is None or not len(testsite.wafer_dies):
            return None

        return WaferShape(
            die_size=DieOffset(testsite.die_size_x, testsite.die_size_y),
            die_offset=DieOffset(testsite.die_offset_x, testsite.die_offset_y),
            dies=[MesDie(**die_dict) for die_dict in testsite.wafer_dies],
        )


@dataclass
class Teg:
    name: str
    mes_id: str

    @property
    def description(self):
        return f"{self.name} ({self.mes_id})"


@dataclass
class TestRequestTestsite:
    name: str
    project_name: str
    wafer_shape: Optional[WaferShape]
    die_selections: list[DieSelection]
    id: int
    db_testsite: Testsite

    def get_image_if_available(self) -> Optional[Image.Image]:
        try:
            image_data = get_wafer_map(self.db_testsite)
            return Image.open(image_data)
        except (FileNotFoundError, ClientError):
            return None

    @staticmethod
    def from_db_model(testsite: Testsite):
        return TestRequestTestsite(
            id=testsite.id,
            name=testsite.name,
            project_name=testsite.project.name,
            wafer_shape=WaferShape.from_testsite(testsite),
            die_selections=[
                DieSelection(**die_selection_preset)
                for die_selection_preset in testsite.die_selection_presets
            ],
            db_testsite=testsite,
        )


class InvalidMaskForTestRequestError(RuntimeError):
    pass


@dataclass
class TestRequestMask:
    name: str
    project_name: str
    testsite: TestRequestTestsite
    tegs: list[Teg]
    id: int

    @staticmethod
    def from_db_model(mask: Mask):
        try:
            assert mask.subdies, "Masks must have Subdies to be used in Test Requests"

            return TestRequestMask(
                id=mask.id,
                name=mask.name,
                project_name=mask.project.name,
                tegs=[
                    Teg(**{"name": teg.name, "mes_id": teg.mes_id})
                    for teg in mask.subdies
                ],
                testsite=TestRequestTestsite.from_db_model(mask.testsite),
            )
        except Exception as e:
            raise InvalidMaskForTestRequestError(str(e)) from e

    @staticmethod
    def assert_is_testable(mask):
        try:
            models.db.session.add(mask)
            models.db.session.flush()
            TestRequestMask.from_db_model(mask)
        except InvalidMaskForTestRequestError as e:
            raise ValidationError(
                f"Cannot enable this mask for testing: {str(e)}"
            ) from e
