import pandas as pd
from maskhub import models
from maskhub.entities.testsite.utils import wafermap_to_coordinates


def get_wafermap_and_error_message_if_exists(test_request_id: int) -> tuple[list[tuple], str]:
    message = ""
    testrequest = models.db.session.get(models.TestRequest, test_request_id)

    if not testrequest:
        return [], "No test request found with the given ID."

    if not testrequest.mask:
        return [], "No mask associated with the test request."

    testsite = testrequest.mask.testsite
    if not testsite:
        return [], "No testsite associated with test request mask."

    testsite_coords = wafermap_to_coordinates(testsite)
    if not testsite_coords:
        message = "No coordinates found for testsite associated with test request mask."

    return testsite_coords, message


def augment_table_with_testsite_coords(coords: list, table_to_augment: pd.DataFrame) -> pd.DataFrame:
    coords_df = pd.DataFrame(coords, columns=["x", "y"])
    unique_wafers = table_to_augment['wafer'].unique()
    all_coords = pd.DataFrame(
        {
            'x': coords_df['x'].repeat(len(unique_wafers)),
            'y': coords_df['y'].repeat(len(unique_wafers))
        }
    )
    all_coords['wafer'] = list(unique_wafers) * len(coords_df)
    merged_coords_counts_df = all_coords.merge(table_to_augment, on=['x', 'y', 'wafer'], how='left')
    merged_coords_counts_df["measured"] = merged_coords_counts_df['measured'].fillna('False')
    merged_coords_counts_df["plot_count"] = merged_coords_counts_df['plot_count'].fillna('0')

    return merged_coords_counts_df
