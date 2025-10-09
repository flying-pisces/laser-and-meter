import re

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.linalg import svd

from maskhub.analysis_functions.die.loss import loss_cutback
from maskhub.analysis_functions.die.ring_loss_cutback import _create_cutback_loss_dataframe, \
    _get_measurement_analysis_results_for_run_die_device_group
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.analysis_keys import get_analysis_keys
from maskhub.analysis_functions.utils.constants import (
    SIGNAL_WAVELENGTH_NM,
    HERALD_WAVELENGTH_NM,
    PUMP_WAVELENGTH_NM
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png
)


def ring_loss_general(die_id: int,
                      run_id: int = None,
                      device_group_id: str = '',
                      additional_loss_measurements: list[dict] = [],
                      weighted_lstsq: bool = True,
                      polyfit_order: int = 4,
                      n_std_filter: int = 4,
                      n_mad_filter: int = 2,
                      r2_ring_bs: float = 0.9,
                      rtl_std_ring_bs: bool = None,
                      output_wavelengths_nm: list[float] = [1530, 1535, 1540, 1545, 1550, 1555, 1560, 1565, 1568],
                      center_wavelength_nm: float = PUMP_WAVELENGTH_NM,
                      signal_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
                      herald_wavelength_nm: float = HERALD_WAVELENGTH_NM) -> AnalysisFunctionOutput:
    """
    Generalized method to extract losses from a DOE of racetracks.It starts from the loss value of the racetracks as a
    function of wavelength from the ring_bs function. Then filters outliers and smooths this data by fitting a
    polynomial. To estimate the losses of the different waveguide types/components that constitute the racetracks, a
    linear system of the type b = Ax is solved, where is a vector of length N (number of racetracks) containing the
    measured roundtrip losses (in mdB) on all racetracks, x is the unknown vector of component and waveguide losses
    (length M) and A is a matrix of coefficients NxM containing total waveguide lenghts and component counts in the
    different racetracks. Optionally (if weighted_lstsq == True) the standard errors in the roundtrip losses (from
    ring_bs) can be used to perform a weighted least squares fit. If losses on certain waveguide types can be extracted
    from cutbacks, these an be assumed as knowns an specified using the additional_loss_measurements, this is a list of
    dictionaries with keys "device_group_id" (e.g. "WG350_CB_W1100"), "component_type" (e.g. "waveguide_wg_W1100" and
    "variable" (e.g "length_um").
    This is part of maaf and it will run on a specific wafer, die and run.

    Args:
        die_id (int): die ID for die screening.
        run_id (int): run IDs corresponding to the wafer.
        device_group_id (str): the name of the device group.
        additional_loss_measurements (list[dict]): List with other cutback loss measurements (see description)
        weighted_lstsq (boo): If true, do weighted least square, if false, don't
        polyfit_order (int): the polyfit order on ln(1-roundtrip_loss) from the meta results of the ring_bs function
        n_std_filter (int): the standard deviation number of std(roundtrip_loss) to filter the outliers
        n_mad_filter (int): the median absolute deviation number of roundtrip_loss to filter the outliers
        analysis_type (str):  type of the analysis with two options, “n_elements” if it is the number of elements or
         "length_um” if um. (it is the length of the devices in device_group_id)
        r2_ring_bs (float) – filters the points where the r2 of the lorentzian fit is below this value before fitting
         them.
        rtl_std_ring_bs (float) – filters the points where the std of the roundtrip_loss is higher than this value
         before fitting them.
        output_wavelengths_nm (list[float]): the wavelength where we want the results for
        center_wavelength_nm: float,          # center wavelength in nm
        signal_wavelength_nm: float,          # signal wavelength in nm
        herald_wavelength_nm: float,          # herald wavelength in nm

    Returns:
        The loss cutback result for specific device_group on the die.
        The :code:`output` fields is specified as follows:
        :code:`output`: ::
            {
                "[center,signal,herald]_wavelength_nm": list[float], # wavelengths for center, signal, herald
                "[center,signal,herald]_component_type": list[str],  # Names of components/waveguide types
                "[center,signal,herald]_component_loss": list[str],  # Component or waveguide losses
                "[center,signal,herald]_component_loss_stdev": list[str],  # Component or waveguide losses error
                "[center,signal,herald]_loss_unit": list[str],       # Loss unit (mdB or mdB/um)
                "[center,signal,herald]_source": list[str],          # Source of extraction, racetracks or cutback DOE
                "other_wls_wavelength_nm": list[float],              # All other wavelengths
                "other_wls_component_type": list[str],               # Names of components/waveguide types
                "other_wls_component_loss": list[str],               # Component or waveguide losses
                "other_wls_component_loss_stdev": list[str],         # Component or waveguide losses standard error
                "other_wls_loss_unit": list[str],                    # Loss unit (mdB or mdB/um)
                "other_wls_source": list[str],                       # Source of extraction, racetracks or cutback DOE



            }

        :code:`meta`: ::

            {
                'interpolated_ring_bs_data': pandas.dataframe,   # filtered ring_bs data of all devices
                'measurement_ids': list[int]                     # measurement ids
            }

    Owner:
        Koen Alexander (kalexander@psiquantum.com)
    """
    # Load all data
    query_results = _get_measurement_analysis_results_for_run_die_device_group(die_id=die_id, run_id=run_id,
                                                                               device_group_id=device_group_id,
                                                                               analysis_function_name="ring_bs")
    cell_names = [m[0] for m in query_results]
    device_ids = [m[6] for m in query_results]
    measurement_ids = [m[7] for m in query_results]

    # Extract table with "loaded_elements"
    def custom_sort_key(key):
        if "length_um" in key:
            return (0, key)  # Group 1: keys with "length_um"
        else:
            return (1, key)  # Group 2: all other keys

    # Get all keys in the loaded element lists
    all_keys = set()
    for device_id in device_ids:
        loaded_elements = get_analysis_keys(device_id)['loaded_elements']
        all_keys.update(loaded_elements.keys())
    # Get large table with all loaded elements
    for idx, device_id in enumerate(device_ids):
        loaded_elements = get_analysis_keys(device_id)['loaded_elements']
        # I want to be able to combine DOEs with different gaps
        gap_keys = [key for key in get_analysis_keys(device_id) if key.startswith("coupler_gap")]
        if len(gap_keys):
            coupler_gap = get_analysis_keys(device_id)[gap_keys[0]]
        else:
            coupler_gap = None

        new_row_df = {
            "device_group_id": [device_group_id],
            "device_id": [device_id],
            "cell_name": [cell_names[idx]]
        }
        if coupler_gap:
            new_row_df["coupler_gap"] = coupler_gap
        for k in sorted(all_keys, key=custom_sort_key):
            if k in loaded_elements.keys():
                new_row_df[k] = loaded_elements[k]
            else:
                new_row_df[k] = 0
        if idx == 0:
            df_summary = pd.DataFrame(new_row_df)
        else:
            df_summary = pd.concat([df_summary, pd.DataFrame(new_row_df)], ignore_index=True)
    df_summary = df_summary.sort_values(by='cell_name').reset_index()
    # In some cases, I saved a parameter called "top_only" for the passives team, not to be added here
    df_summary = df_summary.drop(columns=[col for col in df_summary.columns if
                                          "top_only" in col])
    # Make dataframe with measured roundtrip losses
    # Including a filter step based on Behzad and Brians _create_cutback_loss_dataframe -function

    wavelengths_all = [herald_wavelength_nm, center_wavelength_nm, signal_wavelength_nm] + output_wavelengths_nm
    all_wavelengths_nm = wavelengths_all
    interpolated_data = _create_cutback_loss_dataframe(query_results, wavelengths_all, polyfit_order,
                                                       n_std_filter, r2_ring_bs, n_mad_filter, rtl_std_ring_bs)

    n_rctr = len(interpolated_data)
    fig_rctr, axs_rctr = plt.subplots(int(np.ceil(n_rctr / 4)), 4,
                                      figsize=(22, int(np.ceil(n_rctr / 4)) * 4)
                                      )
    # Ensure axs_rctr is always a 2D array
    axs_rctr = np.atleast_2d(axs_rctr)

    fig = fig_rctr
    axs = axs_rctr

    # Function to split the titel over 2 lines
    def split_title(title):
        midpoint = len(title) // 2
        space_index = title.rfind(' ', 0, midpoint)
        if space_index == -1:  # In case there's no space before midpoint
            space_index = midpoint
        return title[:space_index] + '\n' + title[space_index:]

    roundtrip_loss_plot_order = []
    for idx, row in interpolated_data.iterrows():
        plt.sca(axs[int(np.floor(idx / 4)), idx % 4])

        # Extract and read losses as extracted by ring_bs
        wavelength_nm_init = row["wavelengths"]
        roundtrip_loss_mdB_init = -10 * np.log10(1 - np.array(row["rtl"])) * 1000

        plt.plot(wavelength_nm_init, roundtrip_loss_mdB_init, alpha=0.6, label="Experimental (as reported by ring_bs)")

        # Extract losses as fitted and filted by _create_cutback_loss_dataframe -function
        wavelength_nm_fit = row["output_wavelengths_nm"]
        roundtrip_loss_fit = 1 - np.exp(np.array(row["ln_transmission_output"]))
        roundtrip_loss_mdB_fit = -10 * np.log10(1 - roundtrip_loss_fit) * 1000
        roundtrip_loss_std_fit = np.array(row['roundtrip_loss_std'])
        roundtrip_loss_mdB_std_fit = np.abs(roundtrip_loss_std_fit * roundtrip_loss_mdB_fit / roundtrip_loss_fit)
        r2_fit = row["R2_output"]

        # If any pars of the fit fall outside of the original data range, exclude it
        min_wavelength = min(wavelength_nm_init)
        max_wavelength = max(wavelength_nm_init)
        filtered_wavelength_nm_fit = []
        filtered_roundtrip_loss_fit = []
        filtered_roundtrip_loss_mdB_fit = []
        filtered_roundtrip_loss_std_fit = []
        filtered_roundtrip_loss_mdB_std_fit = []
        filtered_r2_fit = []
        # alternative way of estimating error: local variability of the data points
        filtered_roundtrip_loss_mdB_std_local_var = []

        for w, l1, l2, l3, l4, r in zip(wavelength_nm_fit, roundtrip_loss_fit, roundtrip_loss_mdB_fit,
                                        roundtrip_loss_std_fit, roundtrip_loss_mdB_std_fit, r2_fit):
            if min_wavelength <= w <= max_wavelength:
                filtered_wavelength_nm_fit.append(w)
                filtered_roundtrip_loss_fit.append(l1)
                filtered_roundtrip_loss_mdB_fit.append(l2)
                filtered_roundtrip_loss_std_fit.append(l3)
                filtered_roundtrip_loss_mdB_std_fit.append(l4)
                filtered_r2_fit.append(r)
                # Calculate the alternative error
                wavelengths = np.array(wavelength_nm_init)
                losses = np.array(roundtrip_loss_mdB_init)
                N = 9  # Number of points
                # Get indices of N closest points to w
                closest_indices = np.argsort(np.abs(wavelengths - w))[:N]
                # Compute standard deviation
                local_std = np.std(losses[closest_indices], ddof=1)
                filtered_roundtrip_loss_mdB_std_local_var.append(local_std)

        plt.errorbar(filtered_wavelength_nm_fit, filtered_roundtrip_loss_mdB_fit,
                     yerr=filtered_roundtrip_loss_mdB_std_local_var, fmt='o', alpha=0.6, capsize=5,
                     label=f"Experimental - filtered + polynomial fit (order {polyfit_order})")
        plt.grid(True)
        plt.xlabel("Wavelength (nm)")
        plt.xlim([min(wavelength_nm_init)-1, max(wavelength_nm_init)+1])
        plt.ylabel("Roundtrip loss (mdB)")
        plt.title(split_title(row["names"]), fontsize=8)

        # Write to dataframe
        new_row_df = {
            "device_group_id": [device_group_id],
            "cell_name": [row['names']],
        }
        new_row_df['wavelength_nm'] = [filtered_wavelength_nm_fit]
        new_row_df['r2'] = [filtered_r2_fit]
        new_row_df['roundtrip_loss_std'] = [filtered_roundtrip_loss_std_fit]
        new_row_df['roundtrip_loss'] = [filtered_roundtrip_loss_fit]
        new_row_df["roundtrip_loss_mdB"] = [filtered_roundtrip_loss_mdB_fit]
        new_row_df["roundtrip_loss_mdB_std"] = [filtered_roundtrip_loss_mdB_std_fit]
        new_row_df["roundtrip_loss_mdB_std_local_var"] = [filtered_roundtrip_loss_mdB_std_local_var]
        new_row_df = pd.DataFrame(new_row_df).explode(
            ['wavelength_nm', 'r2', 'roundtrip_loss', 'roundtrip_loss_std', "roundtrip_loss_mdB",
             "roundtrip_loss_mdB_std", "roundtrip_loss_mdB_std_local_var"])
        new_row_df = new_row_df.reset_index()
        new_row_df = new_row_df.drop(columns=['index'])
        if idx == 0:
            df_meas = new_row_df
        else:
            df_meas = pd.concat([df_meas, new_row_df], ignore_index=True)
        roundtrip_loss_plot_order.append(row['names'])
    fig.tight_layout()
    df_meas = df_meas.sort_values(by=['cell_name', 'wavelength_nm']).reset_index()
    # Get data from additional cutbacks
    for idx, loss_source in enumerate(additional_loss_measurements):
        loss_cb_results = loss_cutback(die_id=die_id,
                                       device_group_id=loss_source["device_group_id"],
                                       run_id=run_id,
                                       variable=loss_source["variable"],
                                       variable_length_unit="m", output_wavelengths_nm=wavelengths_all
                                       )
        new_row_df = {
            "component_type": [loss_source['component_type']],
            "wavelength_nm": [loss_cb_results.output['output_wavelength_nm']],
            "loss_dB_m_std": [list(np.array(loss_cb_results.output['output_1sigma']) / 1000)],
            "loss_dB_m": [list(np.array(loss_cb_results.output['output_value']) / 1000)],
            "r2": [loss_cb_results.output['output_r2']],
        }
        if idx == 0:
            df_other_loss_sources = pd.DataFrame(new_row_df)
        else:
            df_other_loss_sources = pd.concat([df_other_loss_sources, pd.DataFrame(new_row_df)], ignore_index=True)
    if len(additional_loss_measurements) == 0:
        df_other_loss_sources = pd.DataFrame(
            columns=["component_type", "wavelength_nm", "loss_dB_m_std", "loss_dB_m", "r2"])
    else:
        df_other_loss_sources = df_other_loss_sources.explode(["wavelength_nm", "loss_dB_m_std", "loss_dB_m", "r2"])
    # Solve for component  Create and solve set of equations, for different wavelengths
    result_df = pd.DataFrame(columns=["component_type", "wavelength_nm", "component_loss", "unit", "source"])
    df_rctr_approx_loss = pd.DataFrame(columns=["cell_name", "wavelength_nm",
                                                "roundtrip_loss_mdB"])  # df with est. roundtrip losses after fit
    for wavelength_nm in all_wavelengths_nm:
        df_meas_single_wl = df_meas[df_meas.wavelength_nm == wavelength_nm]
        if len(df_meas_single_wl):
            df_other_loss_sources_single_wl = df_other_loss_sources[df_other_loss_sources.wavelength_nm == wavelength_nm]
            # Remove negative roundtrip losses and NaNs...
            df_meas_single_wl = df_meas_single_wl[df_meas_single_wl['roundtrip_loss_mdB'] > 0]

            if r2_ring_bs:
                df_meas_single_wl = df_meas_single_wl[
                    df_meas_single_wl['r2'] > r2_ring_bs]  # [df_die_['roundtrip_loss_mdB'] < max_roundtrip_loss_mdB]

            # Extract component and waveguide losses
            rctr_sum_filt = df_summary[df_summary['cell_name'].isin(df_meas_single_wl['cell_name'])]
            rctr_sum_filt = rctr_sum_filt.set_index('cell_name').loc[df_meas_single_wl['cell_name']].reset_index()

            # Add nuknowns for groups of racetracks with different coupler gap
            for gap in df_summary.coupler_gap.unique():
                rctr_sum_filt[f'other_G{gap}'] = rctr_sum_filt['coupler_gap'].apply(lambda val: 1 if val == gap else 0)
            # Set up linear set of equations and solve
            # plt.sca(ax3)
            b = np.array(df_meas_single_wl.roundtrip_loss_mdB).astype(float)
            b_std = np.array(df_meas_single_wl.roundtrip_loss_mdB_std_local_var).astype(float)
            # b_std = [float(x) for x in b_std]
            A = rctr_sum_filt.iloc[:, 5:].to_numpy().astype(float)
            component_types = np.array(rctr_sum_filt.columns)[5:]

            units = []
            source = []
            for c in component_types:
                source.append("Racetrack DOE")
                if c.endswith("count") or c.startswith("other"):
                    units.append("mdB")
                else:
                    units.append("mdB/um")
            pattern = r"(_count|_length_um)$"
            # Remove the suffixes using regex substitution
            component_types = [re.sub(pattern, "", s) for s in component_types]

            component_types_cb = []
            component_loss_cb = []
            component_loss_cb_stdev = []
            units_cb = []
            source_cb = []
            b_offset = np.zeros_like(b)
            b_std_offset = np.zeros_like(b)
            for component_type in df_other_loss_sources_single_wl.component_type.unique():
                cutback_loss = list(df_other_loss_sources_single_wl[
                                        df_other_loss_sources_single_wl.component_type == component_type].loss_dB_m)[
                                   0] / 1000
                cutback_loss_stdev = list(df_other_loss_sources_single_wl[
                                        df_other_loss_sources_single_wl.component_type == component_type].loss_dB_m_std)[
                                   0] / 1000
                component_types_cb.append(component_type)
                component_loss_cb.append(cutback_loss)
                component_loss_cb_stdev.append(cutback_loss_stdev)
                units_cb.append("mdB/um")
                source_cb.append("Cutback DOE")
                if component_type in component_types:
                    cb_idx = list(component_types).index(component_type)
                    b_offset = b_offset - cutback_loss * A[:, cb_idx]
                    b_std_offset = (b_std_offset**2 + (cutback_loss_stdev * A[:, cb_idx])**2)**0.5
                    component_types.pop(cb_idx)  # = np.delete(component_types, cb_idx)
                    units.pop(cb_idx)  # = np.delete(units, cb_idx)
                    source.pop(cb_idx)  # = np.delete(source, cb_idx)
                    A = np.delete(A, cb_idx, axis=1)
            b = b + b_offset
            b_std = (b_std**2 + b_std_offset**2)**0.5

            x, std_errors, b_est = _extract_losses(A, b, b_std=b_std, weighted_lstsq=weighted_lstsq)
            b_approx = b_est - b_offset
            df_rctr_approx_loss = pd.concat([df_rctr_approx_loss, pd.DataFrame(
                {"cell_name": list(df_meas_single_wl.cell_name),
                 "wavelength_nm": wavelength_nm * np.ones(len(df_meas_single_wl)), "roundtrip_loss_mdB": b_approx})],
                                            ignore_index=True)

            new_row_df = {"component_type": component_types_cb + list(component_types),
                          "wavelength_nm": wavelength_nm * np.ones(len(component_types_cb + list(component_types))),
                          "component_loss": component_loss_cb + list(x),
                          "component_loss_stdev": component_loss_cb_stdev + list(std_errors),
                          "unit": units_cb + list(units),
                          "source": source_cb + list(source),
                          }
            result_df = pd.concat([result_df, pd.DataFrame(new_row_df)], ignore_index=True)
    result_df = result_df.sort_values(["wavelength_nm", "source"]).reset_index()
    result_df["component_type"] = result_df["component_type"].astype(str)
    result_df["unit"] = result_df["unit"].astype(str)
    result_df["source"] = result_df["source"].astype(str)
    # Plots: loss vs wavelength for measured racetracks and waveguides/components
    n_comp = len(result_df.component_type.unique())
    fig_comp, axs_comp = plt.subplots(int(np.ceil(n_comp / 4)), 4,
                                      figsize=(22, int(np.ceil(n_comp / 4)) * 4)
                                      )
    # Ensure axs_rctr is always a 2D array
    axs_comp = np.atleast_2d(axs_comp)

    fig = fig_comp
    axs = axs_comp
    idx = 0
    for (component_type,), df_filt in result_df.groupby(["component_type"]):
        plt.sca(axs[int(np.floor(idx / 4)), idx % 4])

        unit = list(df_filt.unit.unique())[0]
        source = list(df_filt.source.unique())[0]
        # plt.plot(df_filt.wavelength_nm, df_filt.component_loss, color='C0' if "Racetrack" in source else "C1",
        #          label=f"Estimated using {source if len(source) < 30 else split_title(source)}", marker='o')

        # Extract values
        x = df_filt.wavelength_nm
        y = df_filt.component_loss
        yerr = df_filt.component_loss_stdev
        color = 'C0' if "Racetrack" in source else 'C1'

        # Plot error bars with horizontal end caps
        plt.errorbar(
            x, y, yerr=yerr,
            fmt='o', color=color,
            capsize=4,  # length of horizontal bars at ends of error bar
            label=f"Est. loss using {source if len(source) < 30 else split_title(source)}\n"
                  f"(±1σ error bars shown)"
        )

        # 95% confidence interval shading (optional but explained)
        ci_95 = 1.96 * yerr
        plt.fill_between(
            x, y - ci_95, y + ci_95,
            color='gray', alpha=0.3, linewidth=0,
            label="95% confidence interval"
        )

        plt.grid(True)
        plt.xlabel("Wavelength (nm)")
        plt.xlim([min(result_df.wavelength_nm)-1, max(result_df.wavelength_nm)+1])
        plt.ylabel(f"Component/waveguide loss ({unit})")
        try:
            plt.ylim([min(0, min(df_filt['component_loss'] - 2*df_filt.component_loss_stdev)),
                      max(df_filt['component_loss'] + 2*df_filt.component_loss_stdev)*1.05])
        except ValueError:  # catches if max() fails due to NaN or inf
            pass  # skip setting ylim if there's an error
        plt.title(component_type if len(component_type) < 30 else split_title(component_type), fontsize=10)
        plt.legend()
        idx = idx + 1
    fig.tight_layout()

    # Final step, plot estimated roundtrip losses based on extracted component/waveguide losses
    fig = fig_rctr
    axs = axs_rctr
    idx = 0
    for idx, cell_name in enumerate(roundtrip_loss_plot_order):
        df_filt = df_rctr_approx_loss[df_rctr_approx_loss["cell_name"] == cell_name]
        plt.sca(axs[int(np.floor(idx / 4)), idx % 4])
        plt.scatter(df_filt.wavelength_nm, df_filt.roundtrip_loss_mdB, color="C2", alpha=0.6, marker='x',
                    label="Calculated from extracted component losses")
        plt.legend()
    fig.tight_layout()

    result_df = result_df.replace({np.nan: None})
    # Output: loss data for all components, herald, pump, signal
    output = {}
    wavelengths = [center_wavelength_nm, herald_wavelength_nm, herald_wavelength_nm]
    wl_name = ["center", "signal", "herald"]
    for idx in range(3):
        filt_results = result_df[result_df.wavelength_nm == wavelengths[idx]]
        output[f"{wl_name[idx]}_wavelength_nm"] = filt_results.wavelength_nm.tolist()
        output[f"{wl_name[idx]}_component_type"] = filt_results.component_type.tolist()
        output[f"{wl_name[idx]}_component_loss"] = filt_results.component_loss.tolist()
        output[f"{wl_name[idx]}_component_loss_stdev"] = filt_results.component_loss_stdev.tolist()
        output[f"{wl_name[idx]}_loss_unit"] = filt_results.unit.tolist()
        output[f"{wl_name[idx]}_source"] = filt_results.source.tolist()

    # Add all wavelengths
    filt_results = result_df[result_df['wavelength_nm'].isin(output_wavelengths_nm)]

    output["other_wls_wavelength_nm"] = filt_results.wavelength_nm.tolist()
    output["other_wls_component_type"] = filt_results.component_type.tolist()
    output["other_wls_component_loss"] = filt_results.component_loss.tolist()
    output["other_component_loss_stdev"] = filt_results.component_loss_stdev.tolist()
    output["other_wls_loss_unit"] = filt_results.unit.tolist()
    output["other_wls_source"] = filt_results.source.tolist()

    return AnalysisFunctionOutput(
        die_id=die_id,
        output=output,
        summary_plot=matplotlib_fig_to_png(fig_comp),
        supplementary_plots=matplotlib_fig_dict_to_png_dict({"racetrack losses": fig_rctr, }),
        meta={'interpolated_ring_bs_data': interpolated_data.to_dict("list"), 'measurement_ids': measurement_ids}
    )


def _extract_losses(A, b, b_std=None, weighted_lstsq=False):
    A = np.array(A)
    b = np.array(b)
    m, n = A.shape
    A_orig = A.copy()  # Keep unweighted A for b_est

    if weighted_lstsq:
        if b_std is None:
            raise ValueError("b_std must be provided for weighted least squares.")
        W = np.diag(1 / np.array(b_std) ** 2)
        A = np.sqrt(W) @ A
        b = np.sqrt(W) @ b
        x, residuals, rank, s = np.linalg.lstsq(A, b, rcond=None)
        cov_x = np.linalg.pinv(A.T @ A)  # No residual_var scaling
    else:
        x, residuals, rank, s = np.linalg.lstsq(A, b, rcond=None)
        if m > n:
            residual_var = residuals[0] / (m - rank) if residuals.size > 0 else 0.0
        else:
            residual_var = 0.0
        cov_x = np.linalg.pinv(A.T @ A) * residual_var

    std_errors = np.sqrt(np.diag(cov_x))
    b_est = A_orig @ x

    # Compute null space to find underdetermined variables
    U, S, Vh = svd(A)
    tol = np.max(S) * max(A.shape) * np.finfo(S.dtype).eps
    null_space = Vh[S < tol, :] if np.any(S < tol) else np.zeros((0, n))
    affected_vars = np.any(np.abs(null_space) > 1e-8, axis=0)

    x[affected_vars] = None
    std_errors[affected_vars] = None
    return x, std_errors, b_est
