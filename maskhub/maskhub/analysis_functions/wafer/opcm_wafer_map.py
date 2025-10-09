from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png
)

import pandas as pd
from sqlalchemy import cast, Integer
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.axes_grid1 import make_axes_locatable
from scipy.interpolate import griddata


def _query_opcm_results(
        wafer_id: int,
        analysis_function_name: str = "opcm_poly",
        opcm_params: list[str] = ['w', 't', 'n', 'g'],
) -> pd.DataFrame:
    """
    Query all the opcm results of given wafer
    """

    query = (
        models.Analysis.query
        .join(models.Die, models.Die.id == models.Analysis.die_id)
        .join(models.Measurement,
              models.Measurement.id == cast(models.Analysis.meta['measurement_id_ring'], Integer))
        .join(models.Device, models.Device.id == models.Measurement.device_id)
        .join(models.device_device_group_association,
              models.device_device_group_association.c.device_id == models.Device.id)
        .join(models.DeviceGroup,
              models.DeviceGroup.id == models.device_device_group_association.c.device_group_id)
        .filter(models.Analysis.function_name == analysis_function_name)
        .filter(models.Die.wafer_id == wafer_id)
        .filter(models.Analysis.is_bad == False)
        .filter(models.Analysis.is_latest == True)
    )

    entities = [
        models.Die.id.label('die_id'),
        models.DeviceGroup.name.label('device_group_name'),
    ]

    # opcm outputs as columns
    entities.extend(
        [models.Analysis.output[key].label(key) for key in opcm_params]
    )
    query = (
        query.with_entities(
            *entities,
            models.Analysis.meta['die_x'].label('die_x'),
            models.Analysis.meta['die_y'].label('die_y'),
            models.Analysis.meta['device_x_ring'].label('chip_x'),
            models.Analysis.meta['device_y_ring'].label('chip_y'),
        )
    )

    df = pd.DataFrame(query.all())
    # Drop columns where all values are NaN (e.g no DC(gap) in opcm device group)
    df = df.dropna(axis=1, how='all')

    return df


# die size library, wafer_id: [die_size_x, die_size_y]
die_size_lib = {
    1284: [2.7, 3.33]
}


def _get_die_size(
        wafer_id: int,
) -> list[float, float]:
    """
    Get die size of mask that given wafer belongs to.
    wafer_id -> mask_id -> get sizes
    """
    def _get_mask_id(
        wafer_id: int,
    ) -> int:
        query = (
            models.Wafer.query
            .filter(models.Wafer.id == wafer_id)
            .join(models.Die, models.Die.wafer_id == models.Wafer.id)
            .join(models.Measurement, models.Measurement.die_id == models.Die.id)
            .join(models.Device, models.Device.id == models.Measurement.device_id)
            .join(models.device_device_group_association,
                  models.device_device_group_association.c.device_id == models.Device.id)
            .join(models.Cell, models.Cell.id == models.Device.cell_id)
            .with_entities(models.Cell.mask_id)
        )

        mask_id = query.first().mask_id

        return mask_id

    mask_id = _get_mask_id(wafer_id)

    return die_size_lib[mask_id]


def opcm_wafer_map(
        wafer_id: int,
        query_die_loc: list[int] = None,
        query_device_loc: list[float] = None,
        analysis_function_name: str = "opcm_poly",
        opcm_params: list[str] = ['w', 't', 'n', 'g'],
        polyfit_order: int = 3,
) -> AnalysisFunctionOutput:
    """
    Get all the OPCM results of given wafer and perform polyfit on every opcm parameters.

    Args:
        wafer_id: int, wafer id
        query_die_loc: [int, int], query die location
        query_device_loc: [float, float], query device x, y location in um
        analysis_function_name: str, analysis function name
        opcm_params: list[str], opcm parameters to fit
        polyfit_order: int, polyfit order

    Returns:
        polyfit_coeffs: dict[list[float]], polyfit coefficients
        residuals: dict[float], polyfit residuals

    Owner:
        Jagang Park (jpark@psiquantum.com)
    """
    df = _query_opcm_results(
        wafer_id=wafer_id,
        analysis_function_name=analysis_function_name,
    )

    die_size_x, die_size_y = _get_die_size(wafer_id)
    # coordinate of opcms (ring) on wafer in cm
    df['wafer_x'] = (df['die_x'] - 0.5) * die_size_x + df['chip_x'] / 1e4
    df['wafer_y'] = (df['die_y'] - 0.5) * die_size_y + df['chip_y'] / 1e4
    df['wafer_r'] = np.sqrt(df['wafer_x'] ** 2 + df['wafer_y'] ** 2)

    # fit OPCM results; as a polynomial of radius
    r = df['wafer_r'].values
    ppoly_dict = {}
    residuals = {}
    for key in opcm_params:
        try:
            z = df[key].values[~np.isnan(df[key].values)]
            r = r[~np.isnan(df[key].values)]
        except KeyError:
            continue

        ppoly = np.polyfit(r, z, polyfit_order)
        ppoly_dict[key] = ppoly
        residuals[key] = np.sqrt(np.mean((z - np.polyval(ppoly, r))**2))
    print(ppoly_dict)
    # 2D interpolation of opcm results at device locations
    # Get interpolated values at query location if provided
    interpolated_values = {}
    if query_die_loc is not None and query_device_loc is not None:
        # Convert die+device location to wafer coordinates in cm
        query_x = (query_die_loc[0] - 0.5) * die_size_x + query_device_loc[0] / 1e4
        query_y = (query_die_loc[1] - 0.5) * die_size_y + query_device_loc[1] / 1e4

        for param in opcm_params:
            try:
                # Get values and coordinates for interpolation
                z = df[param].values[~np.isnan(df[param].values)]
                x = df['wafer_x'].values[~np.isnan(df[param].values)]
                y = df['wafer_y'].values[~np.isnan(df[param].values)]

                # Perform 2D interpolation using griddata
                interpolated_values[param] = float(griddata(
                    (x, y),  # Source points coordinates
                    z,       # Source points values
                    (query_x, query_y),  # Query point
                    method='linear'
                ))
            except KeyError:
                continue
        print(f"interpolated_values: {interpolated_values}")

    fig_wafer_map = _plot_opcm_map(df, wafer_id, query_die_loc, query_device_loc, interpolated_values)
    fig_wafer_fit = _plot_opcm_fit(df, wafer_id, ppoly_dict)
    radial_individual = _plot_radial(df, wafer_id, ppoly_dict)

    return AnalysisFunctionOutput(
        output={
            **{f"polyfit_coeffs_{key}": [float(val) for val in vals] for key, vals in ppoly_dict.items()},
            **{f"residuals_{key}": float(val) for key, val in residuals.items()},
            **{f"interpolated_values_{key}": float(val) for key, val in interpolated_values.items()},
        },
        meta={
            'wafer_id': wafer_id,
            'analysis_function_name': analysis_function_name,
            'polyfit_order': polyfit_order,
        },
        summary_plot=matplotlib_fig_to_png(fig_wafer_map),
        supplementary_plots=matplotlib_fig_dict_to_png_dict({"opcm_poly_fit": fig_wafer_fit} | radial_individual),
        wafer_id=wafer_id,
    )


def _plot_opcm_map(
        df: pd.DataFrame,
        wafer_id: int,
        query_die_loc: list[int],
        query_device_loc: list[float],
        interpolated_values: dict,
):
    die_positions = df[['die_x', 'die_y']].drop_duplicates()
    die_size_x, die_size_y = _get_die_size(wafer_id)

    title = {'w': 'Width (nm)', 't': 'Thickness (nm)', 'n': 'Refractive Index', 'g': 'Gap (nm)'}
    params = [column for column in df.columns if column in ['w', 't', 'n', 'g']]

    if len(interpolated_values) == 3:
        fig, axs = plt.subplots(1, 3, figsize=(18, 6))
    else:
        fig, axs = plt.subplots(2, 2, figsize=(12, 12))
        axs = axs.flatten()

    for i, param in enumerate(params):
        ax = axs[i]
        for _, row in die_positions.iterrows():
            x, y = row['die_x'] * die_size_x, row['die_y'] * die_size_y
            rect = plt.Rectangle(
                (x - die_size_x / 2, y - die_size_y / 2),  # bottom left corner
                die_size_x, die_size_y,                 # width, height
                facecolor='none',     # transparent fill
                edgecolor='#CCCCCC'     # black border
            )
            ax.add_patch(rect)

        # Add wafer outline (circle)
        circle = plt.Circle((0, 0), 15, fill=False, color='k', linestyle='-')
        ax.add_patch(circle)

        scatter = ax.scatter(df.wafer_x, df.wafer_y, c=df[param], cmap='inferno', marker='s', s=15)

        if query_die_loc is not None and query_device_loc is not None:
            query_x = query_die_loc[0] * die_size_x + query_device_loc[0] / 1e4
            query_y = query_die_loc[1] * die_size_y + query_device_loc[1] / 1e4
            ax.scatter(query_x, query_y, c=interpolated_values[param], marker='*', s=100, edgecolor='red',
                       cmap='inferno', vmin=df[param].min(), vmax=df[param].max())
            ax.annotate(f'{interpolated_values[param]:.4f}',
                        (query_x, query_y),
                        xytext=(0, 15),
                        textcoords='offset points',
                        ha='center',
                        va='center',
                        bbox=dict(facecolor='white', edgecolor='none', alpha=0.7))
        ax.set_title(f'OPCM Wafer Map: {title[param]}\nwafer_id: {wafer_id}')
        ax.set_xlabel('Wafer X (cm)')
        ax.set_ylabel('Wafer Y (cm)')
        ax.set_aspect('equal')
        ax.set_xlim(-16, 16)
        ax.set_ylim(-16, 16)
        ax.grid(True, linestyle=':', alpha=0.3)

        divider = make_axes_locatable(ax)
        cax = divider.append_axes("right", size="5%", pad=0.1)
        cbar = plt.colorbar(scatter, cax=cax)
        cbar.formatter.set_powerlimits((-2, 2))  # Use scientific notation more aggressively
        cbar.update_ticks()

    fig.tight_layout()

    plt.close()

    return fig


def _plot_opcm_fit(
        df: pd.DataFrame,
        wafer_id: int,
        ppoly_dict: dict,
):
    die_positions = df[['die_x', 'die_y']].drop_duplicates()
    die_size_x, die_size_y = _get_die_size(wafer_id)

    title = {'w': 'Width (nm)', 't': 'Thickness (nm)', 'n': 'Refractive Index', 'g': 'Gap (nm)'}

    if len(ppoly_dict) == 3:
        fig, axs = plt.subplots(1, 3, figsize=(18, 6))
    else:
        fig, axs = plt.subplots(2, 2, figsize=(12, 12))
        axs = axs.flatten()

    for i, (param, ppoly) in enumerate(ppoly_dict.items()):
        # Draw rectangles for each die position
        # Create circular plot using polar coordinates
        theta = np.linspace(0, 2*np.pi, 360)
        r_plot = np.linspace(0, 15, 151)
        r_grid, theta_grid = np.meshgrid(r_plot, theta)

        # Convert to Cartesian for plotting
        x_grid = r_grid * np.cos(theta_grid)
        y_grid = r_grid * np.sin(theta_grid)

        # Calculate z values using just radius
        z_grid = np.polyval(ppoly, r_grid)
        im = axs[i].pcolormesh(x_grid, y_grid, z_grid, cmap='inferno', shading='auto')

        for _, row in die_positions.iterrows():
            x, y = row['die_x'] * die_size_x, row['die_y'] * die_size_y
            rect = plt.Rectangle(
                (x - die_size_x / 2, y - die_size_y / 2),  # bottom left corner
                die_size_x, die_size_y,                 # width, height
                facecolor='none',     # transparent fill
                edgecolor='#CCCCCC'     # black border
            )
            axs[i].add_patch(rect)

        # Add wafer outline (circle)
        circle = plt.Circle((0, 0), 15, fill=False, color='k', linestyle='-')
        axs[i].add_patch(circle)

        # Set title and labels
        axs[i].set_title(f'OPCM Wafer Map: {title[param]}\nwafer_id: {wafer_id}')
        axs[i].set_xlabel('Wafer X (cm)')
        axs[i].set_ylabel('Wafer Y (cm)')

        # Set equal aspect ratio and limits
        axs[i].set_aspect('equal')
        axs[i].set_xlim(-16, 16)
        axs[i].set_ylim(-16, 16)

        # Add grid (optional)
        axs[i].grid(True, linestyle=':', alpha=0.3)

        # Add colorbar with scientific notation format and consistent size
        divider = make_axes_locatable(axs[i])
        cax = divider.append_axes("right", size="5%", pad=0.1)
        cbar = plt.colorbar(im, cax=cax)
        cbar.formatter.set_powerlimits((-2, 2))  # Use scientific notation more aggressively
        cbar.update_ticks()

    fig.tight_layout()
    plt.close()

    return fig


def _plot_radial(
        df: pd.DataFrame,
        wafer_id: int,
        ppoly_dict: dict,
):
    title = {'w': 'Width (nm)', 't': 'Thickness (nm)', 'n': 'Refractive Index', 'g': 'Gap (nm)'}
    params = [column for column in df.columns if column in ['w', 't', 'n', 'g']]

    figs = {}
    for param in params:
        fig, ax = plt.subplots(figsize=(6, 4.5))
        ax.scatter(df.wafer_r, df[param], c='navy', marker='o', s=15)
        ax.plot(df.wafer_r.sort_values(), np.polyval(ppoly_dict[param], df.wafer_r.sort_values()), c='r', label='Polyfit')
        ax.set_title(f'OPCM Radial Plot: {title[param]}\nwafer_id: {wafer_id}')
        ax.set_xlabel('Radial Distance (cm)')
        ax.set_ylabel(title[param])
        ax.grid()

        figs[f'radial_plot_for_opcm_{param}'] = fig
        plt.close()

    return figs


if __name__ == "__main__":
    result = opcm_wafer_map(
        wafer_id=8844,
        query_die_loc=[1, 1],
        query_device_loc=[1000, 2000],
    )
    print(result.output)
    result.show_summary_plot()
    result.show_supplementary_plots()
