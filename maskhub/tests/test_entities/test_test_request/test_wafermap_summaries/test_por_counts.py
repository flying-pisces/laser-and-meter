from maskhub.entities.test_request.wafermap_summaries.por_counts import get_por_wafermap_summary_plot


def test_no_measurements_found_in_test_request_message_handling(wafer_test_request):
    response = get_por_wafermap_summary_plot(wafer_test_request.id)
    assert response["message"] == "No measurements found for the test request."
    assert isinstance(response["plot_data"], list) and not response["plot_data"]
