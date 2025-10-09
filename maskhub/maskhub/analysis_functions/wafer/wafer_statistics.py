import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
import seaborn as sns
import matplotlib as mpl
from typing import Optional
import flask_sqlalchemy as fs


def wafer_statistics(
        wafer_id: int,
        run_ids: list = None,
        device_group_id: Optional[str] = None,
        device_id: Optional[str] = None,
        function_name: str = None,
        metrics_value_y: str = None,
        metrics_function_y: Optional[str] = None,
        metrics_label_y: Optional[str] = None,
        metrics_function_x: Optional[str] = None,
        metrics_label_x: Optional[str] = None,
        metrics_function_in_output: Optional[bool] = True,
        r2_value_name: Optional[str] = None,
        r2_function_name: Optional[str] = None,
        r2_threshold: Optional[float] = 0.9,
        wafer_map_color: str = 'RdYlGn_r',
        wafer_map_background_bicolors: Optional[list[str]] = ['white', 'lightblue'],
        box_plot_color: str = 'peachpuff',
        wafer_map_annot_fmt: str = '.1f'
):
    """
    This function get the output data of a measurement or die analysis and plot the wafer level statistics, including
      1) a WAFER MAP of a selected single-value output metrics (i.e. metrics_value_y)
      2) a BOX PLOT of the same selected single-value output metrics (i.e. metrics_value_y)
      3) [Optional] a WAFER VIEW of a selected multi-value metrics (i.e. metrics_function_y) as a function of another
         selected multi-value metrics (i.e. metrics_function_x) if the multi-value metrics are provided.
      4) [Optional] a BOX PLOT of a selected multi-value metrics (i.e. metrics_function_y) as a function of another
         selected multi-value metrics (i.e. metrics_function_x) if the multi-value metrics are provided.

    Args:
        wafer_id (int): Integer ID of the wafer
        run_ids (list): A list of integer IDs of the runs which comprise the full wafer data.
        device_group_id (str): [OPTIONAL] Specify the device group name used to filter the analysis output. i.e. There
            are usually multiple device groups in one passive OO run with loss cutback analysis.
        device_id (str): [OPTIONAL] Specify the device name used to filter the analysis output. This is usually used in
            conjunction with a measurement analysis where there may be multiple devices with the same analysis in one
            die. i.e. Small Signal DC VpiL analysis for COAX4.
        function_name (str): Specify the analysis function name used to generate the analysis output you'd like to
            visualize. i.e. :code:`field_dependent_loss_cutback`, :code:`loss_cutback`, etc.
        metrics_value_y (str): Specify the single-value output metrics used for wafer map and single-value box plot.
            Note: This metrics must be in the output of the analysis function. i.e. it can't be in meta.
        metrics_function_y (str): [Optional] Specify the multi-value metrics used for y-axis of the wafer view and
            multi-value box plot. Ex: :code:`fdl_dB_cm` for :code:`field_dependent_loss_cutback`
        metrics_label_y (str): [Optional] Specify the :code:`string` used for the y label of all the plots. If
            :code:`None`, the :code:`string` specified in metrics_value_y and metrics_function_y will be used for the
            single-value and multi-value plots, respectively.
        metrics_function_x (str): [Optional] Specify the multi-value metrics used for x-axis of the wafer view and
            multi-value box plot. Ex: :code:`voltage_V_source` for :code:`field_dependent_loss_cutback`
        metrics_label_x (str): [Optional] Specify the :code:`string` used for the x label of all the plots. If
            :code:`None`, the :code:`string` specified in metrics_function_x will be used.
        metrics_function_in_output (bool): [Optional] :code:`True` if the metrics_function_y/x are in the output of the
            analysis function. :code:`False` if they are in the meta of the analysis function.
        r2_value_name (str): [Optional] Specify the R2 single-value output field used to filter out the non-trustworthy
            data for the wafer map and single-value box plot. If :code:`None`, all data will be shown.
        r2_function_name (str): [Optional] Specify the R2 multi-value output field used to filter out the
            non-trustworthy data for the wafer view and multi-value box plot. If :code:`None`, all data will be shown.
        r2_threshold: [Optional] The R2 threshold below which the data is considered non-trustworthy and therefore,
            will not be shown in the plots. It must be used in conjunction with r2_value_name and/or r2_function_name.
            Default = 0.9.
        wafer_map_color (str): [Optional] Specify the color map used for the wafer map. Default = :code:`RdYlGn_r`. See
            https://matplotlib.org/stable/gallery/color/colormap_reference.html for more options.
        wafer_map_background_bicolors (list of two strings): [Optional] Specify the binary colors used for 1) the
            background color of the wafer map and 2) dies on wafer without data.
            Default: background = :code:`white`, dies_without_data = :code:`light blue`
        box_plot_color (str): [Optional] Specify the color scheme to use for the box plots. Default: :code:`peachpuff`
        wafer_map_annot_fmt (str): [Optional] Specify the format (i.e. number of decimal digits, etc) to display the
            metrics values on the wafer map. Default: :code:`.1f` = 1 decimal digit

    Returns:
        The function returns data that was converted from a Pandas dataframe and used to generate the wafer map.

        The :code:`output` fields is specified as follows:

        :code:`meta`: ::

            {
                'device_group_id': str,        # The device group which the wafer data belongs to
                'device_id': str or None,      # The device which the wafer data belongs to if provided by user. None
                                               # otherwise.
            }

        :code:`output`: ::

            {
                'wafer': list,        # Name of the wafer
                'die_x': list,        # Horizontal die coordinate
                'die_y': list,        # Vertical die coordinate
                'run_id': list,       # Integer ID tied to the run which the data comes from
                'metrics_value_y': list, # i.e. :code:`fdl_15V_signal_value` for :code:`field_dependent_loss_cutback`
                'r2_value_name': list,   # i.e. :code:`fdl_15V_signal_r2` for :code:`field_dependent_loss_cutback`
                'metrics_value_y_good': list,# Metrics_value_y (i.e. :code:`fdl_15V_signal_value_good`) after R2 filter
            }
    """

    if not isinstance(run_ids, list):
        run_ids = [run_ids]

    if not isinstance(wafer_map_background_bicolors, list):
        wafer_map_background_bicolors = [wafer_map_background_bicolors]

    if len(wafer_map_background_bicolors) != 2:
        raise _BackgroundColorError(f"Wafer map background bi-colors should be a list of two strings. Got "
                                    f"{wafer_map_background_bicolors} instead.")

    wafer_map_data, wafer_view_data, device_group, measurement_ids = \
        _get_wafer_data(wafer_id, run_ids, device_group_id, device_id, function_name, metrics_value_y,
                        metrics_function_y, metrics_function_x, metrics_function_in_output, r2_value_name,
                        r2_function_name, r2_threshold)

    summary_plot = _plot_wafer_map(wafer_map_data, device_group, wafer_map_color, wafer_map_background_bicolors,
                                   metrics_value_y, metrics_label_y, r2_value_name, wafer_map_annot_fmt)

    supplementary_plots_dict = dict()
    supplementary_plots_dict[f'Box_Plot_{metrics_value_y}'] \
        = _make_box_plot(wafer_data=wafer_map_data, box_plot_color=box_plot_color, metrics_name_y=metrics_value_y,
                         metrics_label_y=metrics_label_y, r2_name=r2_value_name)
    if not wafer_view_data.empty:
        supplementary_plots_dict[f'Wafer_View_{metrics_function_y}_vs_{metrics_function_x}'] \
            = _plot_wafer_view(wafer_view_data, metrics_function_y, metrics_label_y, metrics_function_x,
                               metrics_label_x, r2_function_name)
        supplementary_plots_dict[f'Box_Plot_{metrics_function_y}_vs_{metrics_function_x}'] \
            = _make_box_plot(wafer_view_data, box_plot_color, metrics_function_y, metrics_label_y, metrics_function_x,
                             metrics_label_x, r2_function_name)

    wafer_map_data.drop('no_data_dies', inplace=True, axis=1)

    return AnalysisFunctionOutput(
        output=wafer_map_data.to_dict("list"),
        wafer_id=wafer_id,
        summary_plot=summary_plot,
        supplementary_plots=supplementary_plots_dict,
        meta={
            'measurement_ids': measurement_ids,
            'device_group_id': device_group,
            'device_id': device_id if device_id else None
        }
    )


def _get_wafer_data(
        wafer_id: int,
        run_ids: list = None,
        device_group_id: str = None,
        device_id: str = None,
        function_name: str = None,
        metrics_value_y: str = None,
        metrics_function_y: str = None,
        metrics_function_x: str = None,
        metrics_function_in_output: bool = True,
        r2_value_name: str = None,
        r2_function_name: str = None,
        r2_threshold: float = 0.9
):
    wafer_data_query = (
        models.Analysis.query
        .join(models.measurement_analysis_association,
              models.measurement_analysis_association.c.analysis_id == models.Analysis.id)
        .join(models.Measurement, models.Measurement.id == models.measurement_analysis_association.c.measurement_id)
        .join(models.Run, models.Run.id == models.Measurement.run_id)
        .join(models.Die, models.Die.id == models.Measurement.die_id)
        .join(models.Wafer, models.Wafer.id == models.Die.wafer_id)
        .join(models.Device, models.Device.id == models.Measurement.device_id)
        .join(models.device_device_group_association,
              models.device_device_group_association.c.device_id == models.Device.id)
        .join(models.DeviceGroup, models.DeviceGroup.id == models.device_device_group_association.c.device_group_id)
        .join(models.Cell, models.Cell.id == models.Device.cell_id)
        .join(models.Mask, models.Mask.id == models.Cell.mask_id)
        .join(models.Testsite, models.Testsite.id == models.Mask.testsite_id)
        .filter(models.Run.id.in_(run_ids))
        .filter(models.Wafer.id == wafer_id)
        .filter(models.Analysis.function_name == function_name)
        .filter(models.Analysis.is_latest == True)
        .filter(models.Analysis.is_bad == False)
    )

    if device_group_id:
        wafer_data_query = (wafer_data_query.filter(models.DeviceGroup.name == device_group_id))

    if device_id:
        wafer_data_query = (wafer_data_query.filter(models.Cell.name == device_id))

    try:
        wafer_dies = pd.DataFrame(wafer_data_query.with_entities(models.Testsite.wafer_dies).distinct().all()[0][0])
    except IndexError:
        raise _QueryReturnNoDataError(
            "No data was returned from query. Check input parameters such as device_group_id and function_name."
        )

    wafer_dies.rename(columns={'x': 'die_x', 'y': 'die_y'}, inplace=True)
    wafer_dies.drop('mes_id', inplace=True, axis=1)

    output_list = [models.Wafer.name, models.Die.x, models.Die.y, models.Measurement.run_id]
    column_names = ['wafer', 'die_x', 'die_y', 'run_id']

    # If r2_name is None, then the data won't be filtered by R2 value.
    if r2_value_name:
        wafer_map_data = _get_output_field(output_list=output_list, field_names=[metrics_value_y, r2_value_name],
                                           data_query=wafer_data_query, df_col_names=column_names)
        wafer_map_data[f'{metrics_value_y}_good'] = wafer_map_data.apply(
            lambda df: df[metrics_value_y] if df[r2_value_name] >= r2_threshold else np.nan, axis=1)
    else:
        wafer_map_data = _get_output_field(output_list=output_list, field_names=[metrics_value_y],
                                           data_query=wafer_data_query, df_col_names=column_names)

    # If metrics_function_x is None, only get metrics_value_y, which output a single value only for each die. Otherwise,
    # get metrics_function_y and metrics_function_x also, which output a list of value for each die.
    wafer_view_data = pd.DataFrame()
    if metrics_function_x and not r2_function_name:
        wafer_view_data = _get_output_field(metrics_function_in_output, output_list,
                                            [metrics_function_x, metrics_function_y], wafer_data_query, column_names)
        wafer_view_data = wafer_view_data.explode([metrics_function_x, metrics_function_y], ignore_index=True)
    if metrics_function_x and r2_function_name:
        wafer_view_data = _get_output_field(metrics_function_in_output, output_list,
                                            [metrics_function_x, metrics_function_y, r2_function_name],
                                            wafer_data_query, column_names)
        wafer_view_data = wafer_view_data.explode([metrics_function_x, metrics_function_y, r2_function_name],
                                                  ignore_index=True)
        wafer_view_data[f'{metrics_function_y}_good'] = wafer_view_data.apply(
            lambda df: df[metrics_function_y] if df[r2_function_name] >= r2_threshold else np.nan, axis=1)

    wafer_dies['wafer'] = wafer_map_data.wafer.unique()[0]
    wafer_map_data = wafer_map_data.merge(wafer_dies, how='right')

    # get device group in case it wasn't provided by the user
    device_group = (wafer_data_query.with_entities(models.DeviceGroup.name).distinct().all()[0][0])

    # get the measurement ids and return them. --> needed for MAAF's general architecture.
    meas_ids = (wafer_data_query.with_entities(models.Measurement.id).distinct().all())
    meas_ids = [mid[0] for mid in meas_ids]

    return wafer_map_data, wafer_view_data, device_group, meas_ids


class _QueryReturnNoDataError(Exception):
    pass


class _BackgroundColorError(Exception):
    pass


def _get_output_field(
        metrics_in_output: bool = True,
        output_list: list = [],
        field_names: list = [],
        data_query: fs.query.Query = None,
        df_col_names: list = None
):
    if metrics_in_output:
        output_list = output_list + [models.Analysis.output[field_name] for field_name in field_names]
    else:
        output_list = output_list + [models.Analysis.meta[field_name] for field_name in field_names]

    df_col_names = df_col_names + field_names

    data_query_output = data_query.with_entities(*output_list).distinct()
    wafer_data = pd.DataFrame(data=data_query_output, columns=df_col_names)

    return wafer_data


def _plot_wafer_map(
        df_wafer: pd.DataFrame = None,
        device_group: str = None,
        wafer_map_color: str = 'RdYlGn_r',
        wafer_map_background_bicolors: list[str] = ['white', 'lightblue'],
        metrics_name: str = None,
        metrics_label: str = None,
        r2_name: str = None,
        wafer_map_annot_fmt: str = '.1f'
):
    plt.rc('font', size=15)
    mn = metrics_name + '_good' if r2_name else metrics_name

    # create wafer map for the dies with data
    df_wafer.drop_duplicates(subset=['wafer', 'die_x', 'die_y'], keep='last', inplace=True, ignore_index=True)
    dfmap = df_wafer.pivot(index='die_y', columns='die_x', values=mn)
    df_wafer['no_data_dies'] = df_wafer.apply(lambda df: True if pd.isnull(df[mn]) else False, axis=1)

    # plot whole wafer including dies without data in a different color
    dfmap = dfmap[::-1]
    dies_no_data = df_wafer.pivot(index='die_y', columns='die_x', values='no_data_dies')
    dies_no_data.fillna(False, inplace=True)
    dies_no_data = dies_no_data[::-1]

    fig, ax = plt.subplots(figsize=(dfmap.shape[1]*1.1, dfmap.shape[0]))
    bkgnd_colors = mpl.colors.ListedColormap(wafer_map_background_bicolors)
    sns.heatmap(dies_no_data, ax=ax, cmap=bkgnd_colors, cbar=False)
    sns.heatmap(dfmap, cmap=wafer_map_color, annot=True, ax=ax, cbar_kws={'label': metrics_label},
                fmt=wafer_map_annot_fmt)
    run_id = df_wafer.run_id.unique()
    plt.title(
        f'Wafer: {df_wafer.wafer.unique()[0]}\nRun: {run_id[~np.isnan(run_id)]}\nDevice Group: '
        f'{device_group}\nMedian = {round(df_wafer[mn].median(), 2)}',
        x=0,
        ha='left',
        fontsize=12
        )

    plt.tight_layout()
    plt.close()

    return matplotlib_fig_to_png(fig)


def _plot_wafer_view(
        df_wafer: pd.DataFrame = None,
        metrics_function_y: str = None,
        metrics_label_y: str = None,
        metrics_function_x: str = None,
        metrics_label_x: str = None,
        r2_name: str = None
):
    plt.rc('font', size=9)
    df_wafer.sort_values(['die_x', 'die_y', 'run_id'], inplace=True)
    df_wafer.drop_duplicates(subset=['wafer', 'die_x', 'die_y', metrics_function_x], keep='last', inplace=True,
                             ignore_index=True)

    nrows = df_wafer.die_y.nunique()
    ncols = df_wafer.die_x.nunique()

    mny = metrics_function_y + '_good' if r2_name else metrics_function_y

    y_label = metrics_label_y if metrics_label_y else metrics_function_y
    x_label = metrics_label_x if metrics_label_x else metrics_function_x

    ymin = np.floor(df_wafer[mny].min())
    ymax = np.ceil(df_wafer[mny].max())

    xmin = np.floor(df_wafer[metrics_function_x].min())
    xmax = np.ceil(df_wafer[metrics_function_x].max())

    fig = plt.figure(figsize=(20, 15))
    run_id = df_wafer.run_id.unique()
    plt.suptitle(f'Wafer: {df_wafer.wafer.unique()[0]}     Run: {run_id[~np.isnan(run_id)]}',
                 fontsize=20
                 )
    for (dx, dy), diegroup in df_wafer.groupby(['die_x', 'die_y']):
        num_row = df_wafer['die_y'].max() - dy + 1
        num_col = dx - df_wafer['die_x'].min()
        idx = (num_row - 1) * ncols + num_col + 1
        plt.subplot(nrows, ncols, idx)
        plt.plot(diegroup[metrics_function_x], diegroup[mny], '-ob')
        plt.title(f'({dx},{dy})')
        plt.grid()
        plt.xlim([xmin, xmax])
        plt.ylim([ymin, ymax])
        plt.xlabel(x_label)
        plt.ylabel(y_label)
        plt.tight_layout()

    plt.close()

    return matplotlib_fig_to_png(fig)


def _make_box_plot(
        wafer_data: pd.DataFrame = None,
        box_plot_color: str = 'peachpuff',
        metrics_name_y: str = None,
        metrics_label_y: str = None,
        metrics_name_x: str = None,
        metrics_label_x: str = None,
        r2_name: str = None
):
    plt.rc('font', size=15)
    fig, ax = plt.subplots(figsize=(10, 8))

    y_name = metrics_name_y + '_good' if r2_name else metrics_name_y
    x_name = metrics_name_x if metrics_name_x else 'wafer'
    y_label = metrics_label_y if metrics_label_y else metrics_name_y
    x_label = metrics_label_x if metrics_label_x else metrics_name_x

    wafer_data_no_na = wafer_data.dropna(subset=y_name, ignore_index=True)
    sns.boxplot(data=wafer_data_no_na, x=x_name, y=y_name, color=box_plot_color, ax=ax)
    plt.xticks(rotation=90)
    plt.ylabel(y_label)
    plt.xlabel(x_label)
    plt.grid()
    plt.tight_layout()
    plt.close()

    return matplotlib_fig_to_png(fig)
