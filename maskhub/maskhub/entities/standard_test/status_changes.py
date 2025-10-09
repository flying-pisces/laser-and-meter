from maskhub import models


def make_standard_test_status_change(standardtest_id, message, user_id):
    status_change = models.StandardTestStatusChange(
        standard_test_id=standardtest_id,
        description=message,
        user_id=user_id,
    )
    models.db.session.add(status_change)
    models.db.session.commit()
