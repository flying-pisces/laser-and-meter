from enum import Enum


class TestRequestStatus(Enum):
    test_definition_inbox = "T&M Inbox"
    incoming_wip = "Incoming WIP"
    operations_inbox = "Operations Inbox"
    pre_queue = "Pre Queue"
    test_queue = "Test Queue"
    engineering_testing = "Engineering Testing"
    testing_in_progress = "In Progress"
    completed = "Completed"
    archived = "Archived"
