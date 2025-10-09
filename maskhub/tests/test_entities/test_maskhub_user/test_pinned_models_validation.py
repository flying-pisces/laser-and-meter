import pytest
from dataclasses import dataclass
from maskhub.entities.maskhub_user.frontend import get_db_models_with_search_support


@dataclass(frozen=True)
class FrontendSearchEndpoint:
    endpoint: str


@pytest.mark.parametrize(
    "frontend_search_endpoints, result",
    [
        pytest.param(
            {
                FrontendSearchEndpoint(endpoint="frontend.measurement_search"),
                FrontendSearchEndpoint(endpoint="frontend.mask_search"),
                FrontendSearchEndpoint(endpoint="frontend.wafer_search")
            },
            ["measurement", "mask", "wafer"],
            id="all_search_endpoints_have_matching_db_models"
        ),
        pytest.param(
            {
                FrontendSearchEndpoint(endpoint="frontend.random_model_1_search"),
                FrontendSearchEndpoint(endpoint="frontend.random_model_2_search"),
                FrontendSearchEndpoint(endpoint="frontend.wafer_search")
            },
            ["wafer"],
            id="only_some_search_endpoints_have_matching_db_models"
        ),
        pytest.param(
            {
                FrontendSearchEndpoint(endpoint="frontend.random_model_1_search"),
                FrontendSearchEndpoint(endpoint="frontend.random_model_2_search"),
                FrontendSearchEndpoint(endpoint="frontend.random_model_3_search")
            },
            [],
            id="no_search_endpoints_have_matching_db_models"
        )
    ],
)
def test_get_db_models_with_search_support(app, mocker, frontend_search_endpoints, result):
    mocker.patch('maskhub.entities.maskhub_user.frontend.current_app.url_map.iter_rules', return_value=frontend_search_endpoints)
    assert sorted(get_db_models_with_search_support()) == sorted(result)
