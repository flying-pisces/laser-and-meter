from flask import url_for


def test_get_user_by_id(aclient, user):
    response = aclient.get(url_for("apiv2.user", id=user.id))
    assert response.status_code == 200

    assert isinstance(response.json, dict)
    assert response.json["jwt"] == "redacted"


def test_get_404_with_bad_id(aclient):
    response = aclient.get(url_for("apiv2.user", id=9999))

    assert response.status_code == 404
