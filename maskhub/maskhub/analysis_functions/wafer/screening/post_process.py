import re
import pandas as pd


def post_process(
    device_infos,
    df_processed,
    dfs_multidevices
):
    mask_filters = pd.Series(
        [True] * len(df_processed), index=df_processed.index
    )
    mask_filters_A = None
    mask_filters_B = None

    filters_str = {}
    mask_filters_dict = {}

    # post processing functions

    for device_info in device_infos:
        device_names = (
            [device_info["name"]]
            if not isinstance(device_info["name"], list)
            else device_info["name"]
        )
        for device_name in device_names:
            if device_info["analysis_type"] == "multi-devices":
                df_key = device_name + "_mean_" + device_info["value"]
            else:
                df_key = device_name + "_" + device_info["value"]
            # Apply postprocessing functions
            if device_info.get("function") is not None:

                def post_func(x):
                    return eval(device_info["function"])

                df_processed[df_key] = df_processed[df_key].apply(post_func)

            # Process filters
            device_filter = device_info.get("filter")
            if device_filter is not None:
                if isinstance(device_filter, list):
                    # device_filter is a list of [filter_A_function,
                    # filter_B_function]
                    if len(device_filter) != 2:
                        raise ValueError(
                            "Filter list must contain exactly two elements.")
                    filter_A_function, filter_B_function = device_filter
                    # Process filter_A_function
                    std_filter = re.match(r"(\d+)sigma", filter_A_function)
                    if std_filter:
                        sigma_val = int(std_filter.group(1))
                        mean = df_processed[df_key].mean()
                        std = df_processed[df_key].std()

                        def filter_A_func(x):
                            return abs(x - mean) <= sigma_val * std
                    else:

                        def filter_A_func(x):
                            return eval(filter_A_function)

                    mask_A = df_processed[df_key].apply(filter_A_func)
                    if mask_filters_A is None:
                        mask_filters_A = mask_A
                    else:
                        mask_filters_A &= mask_A
                    # Process filter_B_function
                    std_filter = re.match(r"(\d+)sigma", filter_B_function)
                    if std_filter:
                        sigma_val = int(std_filter.group(1))
                        mean = df_processed[df_key].mean()
                        std = df_processed[df_key].std()

                        def filter_B_func(x):
                            return abs(x - mean) <= sigma_val * std
                    else:

                        def filter_B_func(x):
                            return eval(filter_B_function)

                    mask_B = df_processed[df_key].apply(filter_B_func)
                    if mask_filters_B is None:
                        mask_filters_B = mask_B
                    else:
                        mask_filters_B &= mask_B
                    # Store individual masks
                    mask_filters_dict[df_key + "_A"] = mask_A
                    mask_filters_dict[df_key + "_B"] = mask_B
                    filters_str[df_key + "_A"] = filter_A_function
                    filters_str[df_key + "_B"] = filter_B_function
                elif isinstance(device_filter, str):
                    # device_filter is a single filter function
                    std_filter = re.match(r"(\d+)sigma", device_filter)
                    if std_filter:
                        sigma_val = int(std_filter.group(1))
                        mean = df_processed[df_key].mean()
                        std = df_processed[df_key].std()

                        def filter_func(x):
                            return abs(x - mean) <= sigma_val * std
                    else:

                        def filter_func(x):
                            return eval(device_filter)

                    if device_info["analysis_type"] == "multi-devices":
                        multidevice_mask = dfs_multidevices[
                            device_name + "_" + device_info["value"]
                        ].apply(
                            lambda row: all(
                                filter_func(column_value)
                                for column_value in row
                            ),
                            axis=1
                        )
                        mask = df_processed.apply(
                            lambda row: multidevice_mask.get(
                                (row["die_x"], row["die_y"]),
                                False
                            ),
                            axis=1
                        )
                    else:
                        mask = df_processed[df_key].apply(filter_func)
                    mask_filters &= mask
                    # Store individual masks
                    mask_filters_dict[df_key] = mask
                    filters_str[df_key] = device_filter
                else:
                    raise ValueError(
                        "device_info['filter'] must be a string or a list "
                        "with two elements."
                    )

    return (
        mask_filters,
        mask_filters_A,
        mask_filters_B,
        mask_filters_dict,
        filters_str
    )
