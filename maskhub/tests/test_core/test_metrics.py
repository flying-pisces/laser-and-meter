def test_metrics_endpoint_collects_relevant_data(aclient):
    metric_endpoint_response = aclient.get("/metrics")
    assert metric_endpoint_response.status_code == 200

    metric_data = metric_endpoint_response.data.decode()
    assert "http_request_duration_seconds" in metric_data
    assert "http_request_total" in metric_data
    assert "http_request_exceptions_total" in metric_data
