from maskhub import models
from maskhub.analysis_functions.utils.constants import (
    SIGNAL_WAVELENGTH_NM,
    HERALD_WAVELENGTH_NM,
    PUMP_WAVELENGTH_NM,
    # C_MPS
)
from maskhub.analysis_functions.utils.queries import (
    device_query,
    measurement_query
)
from maskhub.analysis_functions.measurement.utils import measurement_to_dataset
# from maskhub.analysis_functions.utils.queries import die_title
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
)
# from maskhub.analysis_functions.utils.resonances import peak_detect
from maskhub.analysis_functions.format import AnalysisFunctionOutput
import numpy as np
import pandas as pd
import xarray as xr
from typing import Optional
import matplotlib.pyplot as plt
from scipy.signal import savgol_filter
from scipy.ndimage import gaussian_filter, maximum_filter1d


def gc_de_embed(
    measurement_id: int,
    gc_cell_names: list[str] = ['GCDE_1', 'GCDE_2', 'GCDE_3', 'GCDE_4'],
    use_envelope: bool = True,
    envelope_window_nm: Optional[float] = 5,
    smooth_window_nm: Optional[float] = None,
    smooth_filter: Optional[str] = 'gaussian',
    de_embed_input_only: Optional[bool] = False,
    *Args,
    **Kwargs,
):
    """
    Curve fitting for AMZI, with grating coupler loss de-embedding.

    Args:
        measurement_id: The id of the measurement to analyze.
        gc_cell_names: The cell names of the grating couplers.
        use_envelope[Optional]: Whether to extract the envelope of the de-embedded spectrum, default is True.
        envelope_window_nm[Optional]: The window size for extracting the envelope,default is 5 nm.
        smooth_window_nm[Optional]: The window size for smoothing the de-embedded spectrum, default is None.
        smooth_filter[Optional]: The filter used for smoothing, 'gaussian' or 'savgol', default is 'gaussian'.
        de_embed_input_only[Optional]: only use input for de-embedding instead of (input,output),\
        will cause huge error bar, default is False.

    Returns:
        The Analysis output given the die id, and optionally the run id and device group id.
        Metadata of the analysis including traceability information.

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                "ports": the port of the measurement,
                "XXXX_power": the power of the signal/herald/pump/max wavelength,
                "XXXX_power_envelope": the power of the signal/herald/pump/max wavelength for envelope.
                "valid_measurement": whether the measurement is valid, flag for screening.
            }

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                "ports": the port of the measurement,
                "sampled_wavelength": the sampled wavelength for plotting,
                "sampled_power": the sampled power for plotting,
                "sampled_power_envelope": the sampled power for envelope plotting.
            }
    Owner:
        Jingwei Ling (jling@psiquantum.com)
    """
    # first get the measurement object
    dut_measurement = measurement_query(measurement_id=measurement_id, measurement_type="Spectrum",
                                        ).order_by(models.Measurement.timestamp.desc()).one_or_none()
    dut_ds = stack_ds(measurement_to_dataset(dut_measurement))
    dut_flag = dut_measurement.is_bad is False  # check if the measurement is valid
    # get the die_id, run_id, mask_name
    die_id = dut_measurement.die_id
    run_id = dut_measurement.run_id
    mask_id = dut_measurement.meta['mask_id']
    try:
        gc_df = get_test_df(gc_cell_names, die_id, run_id, mask_id, drop=True)
    except Exception as e:
        raise ValueError(f"Error in getting the grating coupler dataset: {e}")
    # smooth the grating coupler dataset
    for idx, row in gc_df.iterrows():
        gc_df.at[idx, 'dataset'] = smoothen_ds(row['dataset'], smooth_window_nm=5, filter='gaussian')
    # for gc each port, generate a aggregated dataset that contain all the ports combo
    gc_agg = xr.concat(gc_df.dataset, dim='ports')
    # inversion symmetry, flip all the ports to the small to large order and mirror
    # find if all dut ports exist in the grating coupler dataset
    gc_merge = sort_merge_ds(gc_agg)
    if de_embed_input_only:
        gc_merge = gc_merge.reset_index('ports')
        gc_merge = gc_merge.groupby('input').mean()
        dut_output = np.unique(dut_ds['output'].values)
        new_ds = xr.concat(
            [gc_merge.assign_coords(output=out) for out in dut_output],
            dim='output'
        )
        gc_merge = stack_ds(new_ds)

    if de_embed_input_only:
        for input in dut_ds.input.values:
            if input not in gc_merge.input.values.tolist():
                raise ValueError(f"Input {input} not found in the grating coupler dataset.")
    else:
        for port in dut_ds.ports.values:
            if port not in gc_merge.ports.values.tolist():
                raise ValueError(f"Port {port} not found in the grating coupler dataset.")
    # do dembedding for each port/input
    wavelength_nm = dut_ds['wavelength_nm'].values
    gc_interp = gc_merge.interp(wavelength_nm=wavelength_nm)
    dut_dembed = dut_ds - gc_interp
    # smooth the data
    if smooth_window_nm is not None:
        dut_dembed = smoothen_ds(dut_dembed, smooth_window_nm, filter=smooth_filter)
    # if extract envelope
    if use_envelope:
        dut_dembed_envelope = extract_envelope(dut_dembed, envelope_window_nm)
    else:
        dut_dembed_envelope = None

    # get the output
    output = {}
    ports = [list(port) for port in dut_dembed.ports.values.tolist()]
    output['ports'] = ports
    output['optical_in'] = [x[0] for x in ports]
    output['optical_out'] = [x[1] for x in ports]
    output.update(generate_output(dut_dembed, postfix=''))
    if use_envelope:
        output.update(generate_output(dut_dembed_envelope, postfix='_envelope'))

    # get the meta
    meta = {}
    sampled_wl = np.linspace(wavelength_nm[0], wavelength_nm[-1], 21)
    sampled_power = dut_dembed.interp(wavelength_nm=sampled_wl).optical_power_dBm.T
    meta['ports'] = ports
    meta['sampled_wavelength'] = sampled_wl.tolist()
    meta['sampled_power'] = sampled_power.values.tolist()
    if use_envelope:
        sampled_power_envelope = dut_dembed_envelope.interp(wavelength_nm=sampled_wl).optical_power_dBm.T
        meta['sampled_power_envelope'] = sampled_power_envelope.values.tolist()
    # generate the summary plot
    summary_plot = matplotlib_fig_to_png(plot_dembed_spectrum(dut_dembed, dut_dembed_envelope))

    # return the output
    return AnalysisFunctionOutput(
        output={
            **output,
            'valid_measurement': dut_flag
        },
        meta={**meta,
              },
        summary_plot=summary_plot,
        # supplementary_plots=supplementary_plots,
        measurement_id=measurement_id
    )

# for data query


def stack_ds(ds: xr.Dataset) -> xr.Dataset:
    """
    Stack the datasets together.
    """
    ds_ = ds.stack(ports=("input", "output"))
    ds_ = ds_.dropna(dim="ports")
    return ds_


def sort_merge_ds(ds: xr.Dataset) -> xr.Dataset:
    """
    Inversion symmetry, flip all the ports to the small to large order for stacked dataset.
    merge the repeated ports.
    Than, mirror for each port combo and concat the two datasets.

    """
    new_ports = [tuple(sorted(port)) for port in ds.ports.values]
    multi_index = pd.MultiIndex.from_tuples(new_ports, names=["input", "output"])
    ds_new = ds.drop_vars(['ports', 'input', 'output']).copy()
    ds_new = ds_new.assign_coords(ports=("ports", multi_index))
    ds_new = ds_new.groupby("ports").mean()
    mirror_ds = ds_new.copy(deep=True)
    flipped_ports = [tuple(port[::-1]) for port in ds_new.ports.values]
    multi_index = pd.MultiIndex.from_tuples(flipped_ports, names=["input", "output"])
    mirror_ds = mirror_ds.drop_vars(['ports', 'input', 'output'])
    mirror_ds = mirror_ds.assign_coords(ports=("ports", multi_index))
    final_ds = xr.concat([ds_new, mirror_ds], dim='ports')  # concat the two datasets
    return final_ds


def get_test_df(cell_names, die_id, run_id, mask_id, drop=False):
    # Initialize an empty DataFrame
    df = pd.DataFrame(columns=['cell_name', 'device', 'measurement', 'valid_measurement'])
    df['cell_name'] = cell_names
    df['dataset'] = None
    # Iterate over the rows to populate the rest of the columns
    for idx, row in df.iterrows():
        # Query device based on the cell name
        device = device_query(cell_name=row['cell_name'], mask_id=mask_id).one_or_none()
        df.loc[idx, 'device'] = device
        device.mask_id = mask_id
        # Query measurement for the device and other parameters
        m = measurement_query(
            die_id=die_id,
            device_id=device.id,
            run_id=run_id,
            mask_id=mask_id,
            measurement_type="Spectrum"
        ).order_by(models.Measurement.timestamp.desc()).first()

        # Set measurement and 'valid_measurement' status
        df.loc[idx, 'measurement'] = m
        df.loc[idx, 'valid_measurement'] = m is not None and m.is_bad is False
        ds = measurement_to_dataset(m)
        df.at[idx, 'dataset'] = stack_ds(ds)

    # Drop bad measurements and reset the index
    if drop:
        df = df[df['valid_measurement']].reset_index(drop=True)

    return df


def smoothen_ds(ds: xr.Dataset, smooth_window_nm: float, filter='gaussian', polyorder=2) -> xr.Dataset:
    """
    smoothen the dataset with Savitzky-Golay filter or Gaussian filter.

    """
    wavelength_nm = ds['wavelength_nm'].values
    wavelength_range_nm = wavelength_nm[-1] - wavelength_nm[0]
    window_length = int(smooth_window_nm / wavelength_range_nm * len(wavelength_nm))
    if window_length % 2 == 0:
        window_length += 1
    ds_smooth = ds.copy(deep=True)
    if filter == 'gaussian':
        smoothed_data = gaussian_filter(ds.optical_power_dBm.to_numpy(), sigma=(window_length/2, 0))
    elif filter == 'savgol':
        smoothed_data = savgol_filter(ds.optical_power_dBm.to_numpy(), window_length, polyorder, axis=0)
    else:
        raise ValueError("Filter must be 'gaussian' or 'savgol'.")
    ds_smooth.optical_power_dBm.values = smoothed_data

    return ds_smooth


def extract_envelope(ds: xr.Dataset, envelope_window_nm=10) -> xr.Dataset:
    # use maximum filter to extract the envelope for each port
    wavelength_nm = ds['wavelength_nm'].values
    wavelength_range_nm = wavelength_nm[-1] - wavelength_nm[0]
    window_length = int(envelope_window_nm / wavelength_range_nm * len(wavelength_nm))
    ds_new = ds.copy(deep=True)
    for port in ds_new.ports.values:
        data = ds_new.sel(ports=port).optical_power_dBm.to_numpy()
        envelope = maximum_filter1d(data, size=window_length)
        ds_new.optical_power_dBm.loc[dict(ports=port)] = envelope
    # smoothen the envelope
    ds_new = smoothen_ds(ds_new, smooth_window_nm=1, filter='gaussian')
    return ds_new


def generate_output(ds: xr.Dataset, postfix=''):
    output = {}
    signal_slice = slice(SIGNAL_WAVELENGTH_NM-1, SIGNAL_WAVELENGTH_NM+1)
    signal_power = ds.sel(wavelength_nm=signal_slice).optical_power_dBm.mean(dim='wavelength_nm')
    output['signal_power'+postfix] = signal_power.values.tolist()
    herald_slice = slice(HERALD_WAVELENGTH_NM-1, HERALD_WAVELENGTH_NM+1)
    herald_power = ds.sel(wavelength_nm=herald_slice).optical_power_dBm.mean(dim='wavelength_nm')
    output['herald_power'+postfix] = herald_power.values.tolist()
    pump_slice = slice(PUMP_WAVELENGTH_NM-1, PUMP_WAVELENGTH_NM+1)
    pump_power = ds.sel(wavelength_nm=pump_slice).optical_power_dBm.mean(dim='wavelength_nm')
    output['pump_power'+postfix] = pump_power.values.tolist()
    max_power = ds.optical_power_dBm.max(dim='wavelength_nm').values.tolist()
    output['max_power'+postfix] = max_power
    # Convert dBm to milliwatts (10^(dBm/10))
    signal_power_mw = 10 ** (signal_power.unstack('ports') / 10)
    # Sum over output and average over input
    signal_loss = signal_power_mw.sum(dim='output')
    signal_loss = 10*np.log10(signal_loss)  # Convert back to dBm
    signal_loss_sigma = signal_loss.std(dim='input')
    signal_loss = signal_loss.mean(dim='input')
    output['signal_loss'+postfix] = signal_loss.values.item()
    output['signal_loss_sigma'+postfix] = signal_loss_sigma.values.item()
    return output


# plot the spectrum
def plot_dembed_spectrum(ds: xr.Dataset, ds_envelope: xr.Dataset):
    fig, ax = plt.subplots(1, 1, figsize=(10, 6))  # Slightly wider figure

    # Plot the data
    for port in ds.ports.values:
        ds.sel(ports=port).optical_power_dBm.plot(label=str(port), ax=ax)
    if ds_envelope is not None:
        for port in ds_envelope.ports.values:
            ds_envelope.sel(ports=port).optical_power_dBm.plot(
                label=str(port)+'_envelope', ax=ax, linestyle='--')

    ax.set_xlabel('Wavelength (nm)')
    ax.set_ylabel('Optical Power (dBm)')
    ax.set_title('De-embedded Spectrum')

    # Adjust legend (outside the plot to prevent shrinking)
    ax.legend(
        loc='upper left',          # Position inside (optional)
        bbox_to_anchor=(1.02, 1),  # Move outside to the right
        frameon=True,
        title='Ports',
        edgecolor='black',
        ncol=1 if len(ds.ports) < 10 else 2,  # Use 2 columns if too many ports
    )

    plt.tight_layout(rect=[0, 0, 0.85, 1])  # Adjust right margin to fit legend
    plt.close()
    return fig
