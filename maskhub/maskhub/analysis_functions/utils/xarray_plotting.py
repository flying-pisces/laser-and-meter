import xarray as xr
import matplotlib.pyplot as plt
import numpy as np

import matplotlib.cm as cm
import itertools

from maskhub.analysis_functions.utils.xarray import peak_indices
from collections import Counter

MARKER_COLORS = {
    "optimal": "brown",
    "min": "darkred",
    "max": "darkblue",
    "center": "darkred",
    "signal": "black",
    "herald": "purple",
    "gc_peak": "darkblue",
}

MARKER_STYLES = {
    "optimal": "*",
    "min": "*",
    "max": "*",
    "center": "s",
    "signal": "o",
    "herald": "o",
    "gc_peak": "^",
}


def plot_spectrum(
    raw: xr.DataArray,
    plot_title: str,
    processed: xr.DataArray = None,
    sigma: tuple[xr.DataArray, xr.DataArray] = None,
    confidence_interval: tuple[xr.DataArray, xr.DataArray] = None,
    conf_percentage: float = 66,
    figsize: tuple[float, float] = (6.4, 4.8),
    titles: tuple[str, str] = ("raw", "smoothed"),
    markers: dict[str, float] = {},
):
    """Plot the polyfit to a spectrum used to get compact params.

    Notes:
        If the data is >1D, the first dimensions are plot label(s)
        and the last is assumed to be the fitted variable.
        If the data is 1D, the first dimension is the fitted variable.
        Otherwise, the data is invalid for this plotting function.

    Args:
        raw: Unprocessed raw data (must be named in xarray via :code:`.rename()`!).
        plot_title: Plot title for the spectrum.
        processed: The processed data (must be named in xarray via :code:`.rename()`!).
        confidence_interval: The confidence interval to show errors in the parameters. Defaults to None.
        figsize: The figsize for the plot. Defaults to (6.4, 4.8).
        titles: The labels in the legend for the different plots.
        markers: Markers (e.g. wavelengths) mapping labels to specific points in the plot (only supported for ndim == 1)

    Raises:
        AttributeError: if the data is more than 2D.

    Returns:
        Matplotlib figure
    """
    fig = plt.figure(figsize=figsize)

    def _index(arr: xr.DataArray, loc: str, idx: int = None):
        return arr.loc[loc][idx] if idx is not None else arr.loc[loc]

    if raw.ndim > 1:
        dim_coords = [tuple(raw.coords[dim].data.tolist())
                      for dim in raw.dims[:-1]]
        all_coords = list(itertools.product(*dim_coords))
        n_colors = len(set(all_coords))
        repeated = n_colors != len(all_coords)
        colors = cm.rainbow(np.linspace(0, 1, n_colors))
        if repeated:
            num_reps = Counter()
            color_idxs = {}
            plot_idx_list = []
            for coord in all_coords:
                num_reps[coord] += 1
                plot_idx_list.append(num_reps[coord] - 1)
            for idx, coord in enumerate(set(all_coords)):
                color_idxs[coord] = idx
        for idx, coord in enumerate(all_coords):
            loc = {dim: c for dim, c in zip(raw.dims[:-1], coord)}
            dim_str = ",".join(raw.dims[:-1])
            color_idx = color_idxs[coord] if repeated else idx
            plot_idx = plot_idx_list[idx] if repeated and num_reps[coord] > 1 else None
            coord = coord[0] if len(coord) == 1 else coord
            raw_ = _index(raw, loc, plot_idx)
            if processed is not None:
                processed_ = _index(processed, loc, plot_idx)
                raw_.plot(color=colors[color_idx], alpha=0.25)
                processed_.plot(
                    color=colors[color_idx],
                    linewidth=2,
                    label=f"{dim_str}={coord}"
                    if plot_idx == 0 or plot_idx is None
                    else None,
                )
            else:
                raw_.plot(
                    color=colors[color_idx],
                    alpha=1,
                    label=f"{dim_str}={coord}" if plot_idx == 0 else None,
                )
            if confidence_interval is not None:
                upper, lower = confidence_interval
                upper_ = _index(upper, loc, plot_idx)
                lower_ = _index(lower, loc, plot_idx)
                plt.fill_between(
                    raw["wavelength_nm"],
                    lower_,
                    raw_,
                    alpha=0.15,
                    color=colors[color_idx],
                )
                plt.fill_between(
                    raw["wavelength_nm"],
                    raw_,
                    upper_,
                    alpha=0.15,
                    color=colors[color_idx],
                )
                upper_.plot(
                    label=r"$+$" + f"CI({conf_percentage}%)"
                    if plot_idx == 0 or plot_idx is None
                    else None,
                    linewidth=1,
                    color=colors[color_idx],
                    linestyle="dashed",
                )
                lower_.plot(
                    label=r"$-$" + f"CI({conf_percentage}%)"
                    if plot_idx == 0 or plot_idx is None
                    else None,
                    linewidth=1,
                    color=colors[color_idx],
                    linestyle="dashed",
                )
            if sigma is not None:
                upper, lower = sigma
                upper_ = _index(upper, loc, plot_idx)
                lower_ = _index(lower, loc, plot_idx)
                plt.fill_between(
                    raw["wavelength_nm"],
                    lower_,
                    raw_,
                    alpha=0.15,
                    color=colors[color_idx],
                )
                plt.fill_between(
                    raw["wavelength_nm"],
                    raw_,
                    upper_,
                    alpha=0.15,
                    color=colors[color_idx],
                )
                upper_.plot(
                    label=r"$+\sigma$" if plot_idx == 0 or plot_idx is None else None,
                    linewidth=1,
                    color=colors[color_idx],
                    linestyle="dashed",
                )
                lower_.plot(
                    label=r"$-\sigma$" if plot_idx == 0 or plot_idx is None else None,
                    linewidth=1,
                    color=colors[color_idx],
                    linestyle="dashed",
                )
            plt.ylabel(raw.name)
    elif raw.ndim == 1:
        alpha = 0.25 if processed is not None else 1
        raw.plot(label=titles[0], alpha=alpha, color="black")
        if processed is not None:
            processed.plot(label=titles[1], linewidth=2, color="green")
        if confidence_interval is not None:
            upper, lower = confidence_interval
            plt.fill_between(raw[raw.dims[0]], lower,
                             raw, alpha=0.15, color="red")
            plt.fill_between(raw[raw.dims[0]], raw, upper,
                             alpha=0.15, color="blue")
            upper.plot(
                label=r"$+$" + f"CI({conf_percentage}%)",
                linewidth=1,
                color="blue",
                linestyle="dashed",
            )
            lower.plot(
                label=r"$-$" + f"CI({conf_percentage}%)",
                linewidth=1,
                color="red",
                linestyle="dashed",
            )
        if sigma is not None:
            upper, lower = sigma
            plt.fill_between(raw[raw.dims[0]], lower,
                             raw, alpha=0.15, color="red")
            plt.fill_between(raw[raw.dims[0]], raw, upper,
                             alpha=0.15, color="blue")
            upper.plot(label=r"$+\sigma$", linewidth=1, color="blue")
            lower.plot(label=r"$-\sigma$", linewidth=1, color="red")
        for label, m in markers.items():
            x, y = m
            plt.axhline(y=y, color=MARKER_COLORS[label])
            plt.axvline(x=x, color=MARKER_COLORS[label])
            plt.scatter(
                [x],
                [y],
                marker=MARKER_STYLES[label],
                c=MARKER_COLORS[label],
                s=200,
                zorder=10,
                label=f"{label}[{x:.6g},{y:.6g}]",
            )
        plt.ylabel(raw.name)
    else:
        raise AttributeError(
            f"Expected raw.ndim == 1 or 2 but got {raw.ndim}.")

    plt.title(plot_title)
    plt.legend()
    plt.close()

    return fig


def plot_loss_spectrum_polyfit(
    raw: xr.DataArray,
    coeffs: xr.DataArray,
    r2: xr.DataArray,
    labels: list[str],
    variable: str,
    figsize: tuple[float, float] = (6.4, 4.8),
):
    fig = plt.figure(figsize=figsize)
    colors = cm.rainbow(np.linspace(0, 1, len(labels)))
    unit = 'elem' if variable == 'n_elements' else variable
    unit = unit.split('_')[-1] if 'length' in unit else unit
    for i, (label, color) in enumerate(zip(labels, colors)):
        loss = float(-coeffs.sel(degree=1).isel(wavelength_nm=i))
        r2_ = float(r2.isel(wavelength_nm=i))
        est = xr.polyval(raw[variable], coeffs)
        plt.scatter(
            raw[variable],
            raw.isel(wavelength_nm=i),
            color=color,
            marker="o",
            s=15
        )
        est.isel(wavelength_nm=i).plot(
            color=color,
            linewidth=2,
            label=f'{loss:.3g} dB/{unit} @ {label}, r²={r2_:.3g}'
        )

    plt.ylabel('Power (dBm)')
    plt.title('Loss Polyfit')
    plt.legend()
    plt.close()
    return fig


def plot_spectrum_polyfit(
    data: xr.DataArray,
    coeffs: xr.DataArray,
    plot_title: str,
    center: float = 0,
    figsize: tuple[float, float] = (6.4, 4.8),
    sigma: tuple[xr.DataArray, xr.DataArray] = None,
    conf_percentage: float = 95,
    confidence_interval: xr.DataArray = None,
    markers: dict[str, float] = {},
):
    """Plot the polyfit to a spectrum used to get compact params.

    Notes:
        If the data is >1D, the first dimensions are plot label(s)
        and the last is assumed to be the fitted variable.
        If the data is 1D, the first dimension is the fitted variable.
        Otherwise, the data is invalid for this plotting function.

    Args:
        data: Data that was polyfitted (must be named in xarray!).
        coeffs: The coefficients polyfitted to the data
        metric_name: Metric name to be plotted
        plot_title: Plot title for the spectrum.
        center: The center of the polyfit. Defaults to 1.56.
        figsize: The figsize for the plot. Defaults to (6.4, 4.8).

    Raises:
        AttributeError: if the data is more than 2D.

    Returns:
        Matplotlib figure
    """
    if isinstance(confidence_interval, xr.DataArray):
        confidence_interval = (
            xr.polyval(
                data["wavelength_nm"] - center, coeffs + confidence_interval
            ).rename(data.name),
            xr.polyval(
                data["wavelength_nm"] - center, coeffs - confidence_interval
            ).rename(data.name),
        )
    return plot_spectrum(
        raw=data,
        plot_title=plot_title,
        processed=xr.polyval(data["wavelength_nm"] -
                             center, coeffs).rename(data.name),
        confidence_interval=confidence_interval,
        sigma=sigma,
        conf_percentage=conf_percentage,
        figsize=figsize,
        markers=markers,
    )


def plot_spectrum_peaks(data: xr.DataArray, distance: float):
    if not data.ndim == 1:
        raise AttributeError(f"Expected data.ndim == 1 but got {data.ndim}.")
    fig = plt.figure()
    data.rename("Spectrum")
    distance = None if distance == 0 else distance
    upper, lower = peak_indices(data, distance), peak_indices(-data, distance)
    data.plot(color="black", label="data")
    data[upper].plot(color="blue", marker="o",
                     markersize=10, label="upper envelope")
    data[lower].plot(color="red", marker="o",
                     markersize=10, label="lower envelope")
    plt.title("Peak Finding Diagnostic")
    plt.legend()
    plt.close()

    return fig


def deembed_meta_plots(dataset: xr.Dataset):
    figs = {}
    for side in dataset.deembed.side.data:
        title = f"{side.capitalize()} Deembed"
        fig = plt.figure()
        for port in dataset.deembed.port.data:
            dataset.deembed.sel(side=side, port=port).plot(
                label=f"port {port}")
        plt.title(title)
        plt.legend()
        figs[title] = fig
        plt.close()
    fig = plt.figure()
    dataset.io_coupler_spectra.plot()
    title = "IO Coupler Spectra Estimate"
    plt.title(title)
    figs[title] = fig
    plt.close()
    return figs


def fom_xarray_plot(fom_dict: dict[str, xr.DataArray], fom, title: str):
    fig = plt.figure()
    val = fom_dict[fom]
    val.copy().sortby(list(val.dims)).plot()
    plt.title(title)
    plt.close()
    return fig
