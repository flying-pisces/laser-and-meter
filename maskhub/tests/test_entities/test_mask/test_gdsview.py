from flask import url_for


def test_batch_polygons(app, aclient, mask, jwt_user):
    """Test that we can fetch geometry for many cells in a single shot"""
    response = aclient.get(
        url_for("frontend.batch_polygons", cell_ids="1,2,3"),
    )
    assert response.status_code == 200
