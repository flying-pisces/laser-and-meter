from enum import Enum


class WaferTypes(str, Enum):
    full_flow = "Full-Flow"
    short_loop = "Short-Loop"


class Statuses(str, Enum):
    planning = "Planning"
    processing = "Processing"
    delivered = "Delivered"
    gating = "Gating"
    production = "Production"
