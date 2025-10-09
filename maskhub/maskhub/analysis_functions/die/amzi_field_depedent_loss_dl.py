from maskhub.analysis_functions.device_group.amzi_field_dependent_loss import (
    amzi_fdl_cutback,
)
from maskhub.analysis_functions.utils.queries import device_group_query, die_query


def amzi_fdl_cutback_dl(
    die_id: int,
    device_group_id: str = None,
    **kwargs,
):
    """
    A wrapper function to use the amzi_fdl_cutback function as a die-level function.
    TODO: add proper query for device_group level function and delete this function.
    """
    # the manifest has been wrongly using the device_group_id as the device_group_name
    device_group_name = device_group_id
    die = die_query(die_id=die_id).one_or_none()
    mask_id = die.measurements[0].meta["mask_id"]
    print(f"mask_id: {mask_id}")
    # notice that different mask can have different device_group_name with the same name
    device_group = device_group_query(
        mask_id=mask_id, device_group_name=device_group_name
    ).one_or_none()
    device_group_id = device_group.id
    print(f"device_group_id: {device_group_id}")
    return amzi_fdl_cutback(
        device_group_id=device_group_id,
        die_id=die_id,
        **kwargs,
    )
