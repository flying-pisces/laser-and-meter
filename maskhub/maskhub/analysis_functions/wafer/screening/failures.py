def identify_failures(df_processed, mask_filters_dict):
    """
    Identify which filters each die failed and generate a key map.

    Args:
        df_processed (DataFrame): Processed DataFrame of dies.
        mask_filters_dict (dict): Dictionary of filter names to boolean pass/fail lists.

    Returns:
        tuple: (List of failure keys per die, filter metadata dictionary, device map string)
    """
    num_dies = len(df_processed)
    failed_keys = [""] * num_dies
    filters_dict = {}
    filter_keys = []

    # Assign single-character keys (e.g., 'a', 'b', 'c') to filters (excluding *_A filters)
    for i, (filter_name, mask_filter) in enumerate(mask_filters_dict.items()):
        if filter_name.endswith("_A"):
            continue
        filter_key = chr(ord("a") + len(filter_keys))
        filters_dict[filter_key] = (filter_name, mask_filter)
        filter_keys.append(filter_key)

    # Determine failed filters for each die
    for die_index in range(num_dies):
        failed = [key for key, (_, mask) in filters_dict.items() if not mask[die_index]]
        failed_keys[die_index] = ''.join(failed)

    # Generate a map of filter keys to filter names
    device_map_lines = [f"{key}: {filters_dict[key][0]}" for key in filter_keys]
    device_map = "\n".join(device_map_lines)

    return failed_keys, filters_dict, device_map
