from enum import Enum


class Priorities(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class Statuses(str, Enum):
    to_review = "To-Review"
    in_progress = "In-Progress"
    completed = "Completed"
    rejected = "Rejected"
