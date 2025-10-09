import jwt
import pytest
from flask import current_app, url_for
from maskhub import models
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import get_current_user


@pytest.fixture()
def non_secret_signed_token():
    user = dict(roles=[roles.USER], username="dummy2")
    return jwt.encode(user, "dummy_secret", algorithm="HS256")


@pytest.fixture()
def non_secret_signed_token_user(database, non_secret_signed_token):
    maskhub_user = models.MaskhubUser(name="dummy2", username="dummy2", jwt=non_secret_signed_token)
    models.db.session.add(maskhub_user)
    models.db.session.commit()

    return maskhub_user


@pytest.fixture()
def secret_signed_token():
    user = dict(roles=[roles.USER], username="dummy2")
    return jwt.encode(user, current_app.config["SECRET_KEY"], algorithm="HS256")


def test_require_api_token_fails_if_token_not_in_db(client, user, non_secret_signed_token):
    # API for project uses require_api_token() via crud
    response = client.post(
        url_for("apiv2.projects"),
        data=dict(name="testproject", owner_id=user.id, is_protected=False),
        headers={"X-API-KEY": non_secret_signed_token},
    )
    assert response.status_code == 401
    assert "Could not find username and corresponding token in database." in response.json["message"]


@pytest.mark.parametrize(
    "maskhub_user_fixture_name",
    [
        pytest.param("user", id="token_signed_with_app_secret_and_in_db"),
        pytest.param("non_secret_signed_token_user", id="token_not_signed_with_app_secret_and_in_db"),
    ],
    ids=lambda data: data[0],
)
def test_require_api_token_succeeds(client, request, maskhub_user_fixture_name, user, non_secret_signed_token_user):
    # API for project uses require_api_token() via crud
    assert models.Project.query.count() == 0
    user = request.getfixturevalue(maskhub_user_fixture_name)
    response = client.post(
        url_for("apiv2.projects"),
        data=dict(name="testproject", owner_id=user.id, is_protected=False),
        headers={"X-API-KEY": user.jwt},
    )
    assert response.status_code == 200
    assert models.Project.query.count() == 1


def test_get_current_user_succeeds_with_secret_signed_token_in_db(client, mocker, user):
    mock_get_current_user = mocker.patch("maskhub.entities.mask.api.get_current_user", side_effect=get_current_user)
    assert models.Mask.query.count() == 0
    response = client.post(
        url_for("apiv2.masks"),
        data=dict(name="testmask"),
        headers={"X-API-KEY": user.jwt},
    )
    assert response.status_code == 200
    assert models.Mask.query.count() == 1
    assert mock_get_current_user.call_count == 1


def test_get_current_user_fails_if_token_not_in_db(mocker, database, client, secret_signed_token):
    response = client.post(
        url_for("apiv2.masks"),
        data=dict(name="testmask"),
        headers={"X-API-KEY": secret_signed_token},
    )
    assert response.status_code == 401
    assert "Could not find username and corresponding token in database." in response.json["message"]


def test_get_current_user_fails_with_non_secret_signed_token(mocker, client, non_secret_signed_token_user):
    mock_get_current_user = mocker.patch("maskhub.entities.mask.api.get_current_user", side_effect=get_current_user)
    with pytest.raises(jwt.exceptions.InvalidSignatureError):
        client.post(
            url_for("apiv2.masks"),
            data=dict(name="testmask"),
            headers={"X-API-KEY": non_secret_signed_token_user.jwt},
        )
    assert mock_get_current_user.call_count == 1
