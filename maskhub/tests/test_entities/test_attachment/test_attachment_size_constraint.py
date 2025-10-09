import pytest
from maskhub import models
from sqlalchemy.exc import IntegrityError


BYTES_PER_FIVE_HUNDRED_MB = 524_288_000


def test_large_size_attachment_fails(project, user):
    attachment = models.Attachment(
        name="Attachment1",
        target_model_name=models.Project.model_name,
        target_model_id=project.id,
        maskhub_user_id=user.id,
        path="random_path.txt",
        extension=".txt",
        size=BYTES_PER_FIVE_HUNDRED_MB + 1,
    )
    with pytest.raises(IntegrityError):
        models.db.session.add(attachment)
        models.db.session.commit()


def test_small_size_attachment_succeeds(project, user):
    assert models.Attachment.query.count() == 0
    attachment = models.Attachment(
        name="Attachment1",
        target_model_name=models.Project.model_name,
        target_model_id=project.id,
        maskhub_user_id=user.id,
        path="random_path.txt",
        extension=".txt",
        size=BYTES_PER_FIVE_HUNDRED_MB - 1,
    )
    models.db.session.add(attachment)
    models.db.session.commit()
    assert models.Attachment.query.count() == 1
