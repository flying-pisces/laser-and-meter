import base64
import pickle
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from typing import Union

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from lmfit.models import LinearModel
from matplotlib.ticker import EngFormatter, PercentFormatter
from PIL import Image, ImageDraw
from scipy.stats import norm

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement import MEASUREMENT_TYPE_MAP
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png


def get_analyses_results(analysis_ids: Union[list[int], int]) -> list[dict]:
    """Pull the analysis results, including plots, from MaskHub."""
    if isinstance(analysis_ids, int):
        analysis_ids = [analysis_ids]

    def get_analysis_results(id):
        response = requests.get(f"https://maskhub.psiquantum.com/api/v2/analysis/{id}")
        response_dictionary = response.json()

        for title, binary in response_dictionary["plots"].items():
            response_dictionary["plots"][title] = Image.open(BytesIO(base64.b64decode(binary)))

        return response_dictionary

    with ThreadPoolExecutor() as executor:
        analyses_results = executor.map(get_analysis_results, analysis_ids)

    return list(analyses_results)


def get_local_analysis_results(measurement_ids, path="/Users/cwilen/Desktop/run_summaries/SW_241022"):
    path = Path(path) / "analysis_db"
    results = []
    for mid in measurement_ids:
        try:
            with open(path / f"{mid}.pk", "rb") as f:
                res = pickle.load(f)
            res["function_name"] = res["function"]
            del res["function"]
            results.append(res)
        except Exception as e:
            results.append(None)
            print(f"Loading analysis for measurement {mid} failed: {str(e)}")
    return results


def _plot_thresh(df, selected_atten, noise_thresh, other_threshs={}):
    # df.thresholds = [
    #     np.pad(threshs, (0, df.thresholds.apply(len).max() - len(threshs)), constant_values=np.nan)
    #     for threshs in df.thresholds
    # ]
    df["signal_heights"] = [
        np.pad(np.array(centers) - centers[0], (0, df.signal_height_centers.apply(len).max() - len(centers)), constant_values=np.nan)
        for centers in df.signal_height_centers
    ]
    df.separation_fidelities = [
        np.pad(fids, (0, df.separation_fidelities.apply(len).max() - len(fids)), constant_values=np.nan)
        for fids in df.separation_fidelities
    ]

    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("$V_{bias}$ (V)")
    ax.set_ylabel("$V_{thresh}$ (V)")
    df_sel = df[df.optical_attenuation_dB == selected_atten]
    biases = df_sel.voltage_source_V.values
    # threshs = np.array(df_sel.thresholds.to_list())
    threshs = np.array(df_sel.signal_heights.to_list())
    fidelities = np.array(df_sel.separation_fidelities.to_list())
    for threshs_, fids in zip(threshs.T, fidelities.T):
        ax.scatter(biases, threshs_)
        if np.sum(~np.isnan(threshs_)) >= 2:
            fit = LinearModel().fit(threshs_, x=biases, nan_policy="omit")
            ax.axline((0, fit.params["intercept"].value), slope=fit.params["slope"].value)
        for i, (x, y) in enumerate(zip(biases, threshs_)):
            if np.all(~np.isnan([x, y])):
                ax.text(x - 2e-3, y + 2e-3, f"{100*(1-fids[i]):.2f}%", ha="right")
    ax.axhline(noise_thresh, c="k", label="noise thresh")
    for name, thresh in other_threshs.items():
        ax.axhline(thresh, c="k", ls="--", label=f"{name} thresh")
    ax.legend()

    plt.close()

    return matplotlib_fig_to_png(fig)


def _select_attenuation(atten_analysis, df_output, target_rate=10e6, default_attenuation=30):
    """
    Finds the attenuation from the attenuation sweep analysis that most closely matches the target rate.  The attenuation in df_output that
    most closely matches this attenuation is then returned.
    """
    if atten_analysis:
        evaluated_rates = atten_analysis["parameters"]["target_rates"]
        closest_rate_idx = np.argmin(np.abs(np.array(evaluated_rates) - target_rate))
        closest_atten = atten_analysis["output"]["attenuation_for_rates"][0][closest_rate_idx]
        if closest_atten is None or ~np.isfinite(closest_atten):
            closest_atten = default_attenuation
    else:
        closest_atten = default_attenuation
    atten_cols = set(df_output.columns) & {"attenuation_dB", "optical_attenuation_dB"}
    atten_col = next(iter(atten_cols))
    attens = df_output[atten_col].unique()
    selected_atten = attens[np.argmin(np.abs(np.array(attens - closest_atten)))]
    return df_output.groupby(atten_col).get_group(selected_atten)


def _select_bias(df):
    bias_cols = set(df.columns) & {"voltage_source_V"}
    bias_col = next(iter(bias_cols))
    return df.groupby(bias_col).get_group(df[bias_col].max())


def _plot_phase_space(thresh_mid, tt_analysis, pcr_analysis, atten_analysis, target_rate=10e6):
    fig1, ax1 = plt.subplots(figsize=(6.4, 4.8))
    ax1.set_xscale("log")
    ax1.set_xlabel("False Count Rate")
    ax1.set_ylabel("Percent of 1-photons detected")
    ax1.yaxis.set_major_formatter(PercentFormatter(1))

    fig2, ax2 = plt.subplots(figsize=(6.4, 4.8))
    ax2.set_yscale("log")
    ax2.xaxis.set_major_formatter(EngFormatter("V"))
    ax2.set_xlabel("Trigger level")
    ax2.set_ylabel("Detection PDF")
    ax2.plot([], [], "k", label="noise")

    meas_thresh = models.Measurement.query.get(thresh_mid)
    df_tt_output = pd.DataFrame(tt_analysis["output"])
    df_pcr_output = pd.DataFrame(pcr_analysis["output"])
    df_thresh = measurement_to_dataframe(meas_thresh)

    pdf_max = 0
    pdf_min = 1
    for i, (bias, df_sel) in enumerate(df_tt_output.groupby("voltage_source_V")):
        tt_out = _select_attenuation(atten_analysis, df_sel, target_rate=target_rate).iloc[0]
        pcr_out = _select_attenuation(atten_analysis, df_pcr_output, target_rate=target_rate).iloc[0]
        bias_label = EngFormatter("A").format_data(pcr_out.v_to_i_intercept + pcr_out.v_to_i_slope * bias)

        v_thresh = tt_out.signal_height_axis
        fwhm2std = 1 / 2 / np.sqrt(2 * np.log(2))
        if len(tt_out.signal_height_centers) > 1:
            gauss_fit = (
                np.sqrt(2 * np.pi)
                * np.interp(tt_out.signal_height_centers[1], v_thresh, tt_out.signal_height_pdf)
                * tt_out.signal_height_fwhms[0]
                * fwhm2std
                * norm(
                    # location is shifted to zero out any drift
                    loc=tt_out.signal_height_centers[1] - tt_out.signal_height_centers[0],
                    scale=tt_out.signal_height_fwhms[0] * fwhm2std,
                ).pdf(v_thresh)
            )
            cdf_ = np.cumsum(np.flip(gauss_fit))
            cdf = np.flip(cdf_ / cdf_[-1])

            pdf_max = max(pdf_max, np.max(tt_out.signal_height_pdf))
            pdf_min = min(pdf_min, 1 / (np.sum(tt_out.signal_height_pdf) * np.diff(v_thresh[:2])))
            ax2.plot(v_thresh, tt_out.signal_height_pdf, f"C{i}", label=f"{bias_label}")
            ax2.plot(np.array(v_thresh) + tt_out.signal_height_centers[0], gauss_fit, f"C{i}:")
            cps_thresh_interp = np.interp(
                v_thresh, df_thresh.counter_voltage_threshold_V, df_thresh.count_rate_measured_cps, left=np.nan, right=np.nan
            )
            normalized_cps_thresh = (
                -np.diff(cps_thresh_interp) / np.nansum(cps_thresh_interp) / np.diff(df_thresh.counter_voltage_threshold_V[:2])
            )
            ax2.plot(np.array(v_thresh)[:-1][normalized_cps_thresh > 0], normalized_cps_thresh[normalized_cps_thresh > 0], "k")

            ax1.plot(cps_thresh_interp, cdf, f"C{i}:", label=f"{bias_label}")
            if np.isfinite(pcr_out.efficiency_at_dc_budget):
                ax1.plot(cps_thresh_interp, cdf * pcr_out.efficiency_at_dc_budget, f"C{i}", label=f"{bias_label}; incl. IDE")
    ax2.set_ylim(bottom=pdf_min / 10, top=2 * pdf_max)
    ax1.axvline(1e6, ls="--", c="k")
    ax1.legend(title="Bias")
    ax2.legend(title="Bias")
    # ax.legend(["Thresh sweep", "TT light=0"])

    plt.close()

    return matplotlib_fig_to_png(fig1), matplotlib_fig_to_png(fig2)


def _select_analysis_by_type(analyses, valid_names):
    for analysis in analyses:
        if analysis is not None and analysis["function_name"] in valid_names:
            return analysis
    return None


def create_pnrd_summary_dashboard(measurement_ids, analysis_ids, target_rep_rate=3e6):
    """
    PNRDs are characterized through five measurements: IV, threshold sweep, attenuation sweep, time traces, and PCRs.
    The results from these measurements and their respective analyses are brought together and summarized here, with the
    main figures from each analysis represented in a separate panel.  For measurements with multiple options
    (timetraces, for example), the attenuation closest to that found by the attenuation sweep, and the maximum bias, are
    selected.  Additionally, the results from the timetrace are represented in an additional plot showing how the
    thresholds change as a function of bias.
    """
    measurements = [models.Measurement.query.get(mid) for mid in measurement_ids]
    # analyses = [models.Analysis.query.get(aid) for aid in analysis_ids]
    analyses = get_analyses_results(analysis_ids)
    # analyses = get_local_analysis_results(measurement_ids)
    main_image = Image.new("RGB", (3 * 640, 3 * 480), color="white")
    output = []

    analysis_atten = _select_analysis_by_type(analyses, {"pnrd_attenuation_sweep"})

    # IV
    analysis = _select_analysis_by_type(analyses, {"pnrd_iv"})
    if analysis is not None:
        main_image.paste(analysis["plots"]["Summary"], (0 * 640, 0 * 480))

    # Noise threshold
    analysis = _select_analysis_by_type(analyses, {"pnrd_noise_threshold"})
    if analysis is not None:
        main_image.paste(analysis["plots"]["Summary"], (1 * 640, 0 * 480))
        noise_thresh = analysis["output"]["trigger_levels_V"][0] or np.nan
    else:
        noise_thresh = np.nan
    output.append(pd.Series({"noise_level_V": noise_thresh}))

    # Attenuation sweep
    analysis = _select_analysis_by_type(analyses, {"pnrd_attenuation_sweep"})
    if analysis is not None:
        main_image.paste(analysis["plots"]["Summary"], (2 * 640, 0 * 480))

    other_threshs = []

    d = ImageDraw.Draw(main_image)
    d.text((1.5 * 640, 3.5 * 480 - 100), "Trigger thresholds:", anchor="rs", fill="black", font_size=16)
    d.text((1.5 * 640, 3.5 * 480 - 50), "Noise: ", anchor="rs", fill="black", font_size=16)
    d.text((1.5 * 640, 3.5 * 480 - 50), f"{1e3 * noise_thresh:.2f} mV", anchor="ls", fill="black", font_size=16)

    other_threshs = {
        meas.type: meas.test_meta["test_conditions"]["TestMethod"]["counter_voltage_threshold_V"]  # scope_trigger_level_V
        for meas in measurements
        if meas.type in ["detector_pcr"]
    }
    for i, (name, thresh) in enumerate(other_threshs.items()):
        d.text((1.5 * 640, 3.5 * 480 + i * 50), f"{name}: ", anchor="rs", fill="black", font_size=16)
        d.text(
            (1.5 * 640, 3.5 * 480 + i * 50),
            f"{1e3 * thresh:.2f} mV",
            anchor="ls",
            fill=("green" if thresh >= noise_thresh else "red"),
            font_size=16,
        )

    # Timetraces
    analysis = _select_analysis_by_type(analyses, {"detector_timetraces"})
    if analysis is not None:
        df_output = pd.DataFrame(analysis["output"])
        df_output_ = _select_attenuation(analysis_atten, df_output, target_rate=target_rep_rate)
        selected_row = _select_bias(df_output_).iloc[0]
        selected_plot = analysis["plots"][selected_row["fig_name"]]
        main_image.paste(selected_plot, (0 * 640, 1 * 480))

        selected_row["signal_heights"] = np.array(selected_row["signal_height_centers"]) - selected_row["signal_height_centers"][0]
        selected_row["median_decay_time"] = np.median(selected_row["decay_times"])
        output.append(selected_row[["signal_heights", "median_decay_time", "mean_photon_number", "mean_rep_rate"]])

        main_image.paste(
            Image.open(
                _plot_thresh(
                    pd.DataFrame(analysis["output"]),
                    selected_row["optical_attenuation_dB"],
                    noise_thresh,
                    other_threshs,
                )
            ),
            (0 * 640, 2 * 480),
        )

    # PCR
    analysis = _select_analysis_by_type(analyses, {"detector_pcr"})
    if analysis is not None:
        df_output = pd.DataFrame(analysis["output"])
        selected_row = _select_attenuation(analysis_atten, df_output, target_rate=target_rep_rate).iloc[0]
        pcr_plot = analysis["plots"][selected_row["pcr_fig_name"]]
        plateau_plot = analysis["plots"][selected_row["plateau_fig_name"]]
        main_image.paste(pcr_plot, (1 * 640, 1 * 480))
        main_image.paste(plateau_plot, (2 * 640, 1 * 480))
        output.append(selected_row[["efficiency_at_dc_budget"]])

    # phase space figure
    try:
        thresh_mid = next(measurement.id for measurement in measurements if measurement.type == "PNRD Flood - PNRD thresh")
        tt_analysis = _select_analysis_by_type(analyses, {"detector_timetraces"})
        pcr_analysis = _select_analysis_by_type(analyses, {"detector_pcr"})
        fig1, fig2 = _plot_phase_space(thresh_mid, tt_analysis, pcr_analysis, analysis_atten, target_rate=target_rep_rate)
        main_image.paste(Image.open(fig2), (1 * 640, 2 * 480))
        main_image.paste(Image.open(fig1), (2 * 640, 2 * 480))
    except Exception:
        pass

    return main_image, pd.concat(output)


def summarize_pnrd_device(wafer_name, die_id, device_id, dataset_id, target_rate=50e6):
    df_ = pd.DataFrame(
        models.Measurement.query.join(models.Device)
        .join(models.device_device_group_association, models.Device.id == models.device_device_group_association.c.device_id)
        .join(models.DeviceGroup, models.DeviceGroup.id == models.device_device_group_association.c.device_group_id)
        .join(models.measurement_dataset_association, models.Measurement.id == models.measurement_dataset_association.c.measurement_id)
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        .join(models.Run)
        .join(models.measurement_analysis_association)
        .join(models.Analysis, models.measurement_analysis_association.c.analysis_id == models.Analysis.id)
        # .filter(models.Analysis.is_bad == False)  # noqa
        # .filter(models.Analysis.is_latest == True)  # noqa
        .filter(models.Wafer.name == wafer_name)
        .filter(models.Die.id == die_id)
        .filter(models.Device.id == device_id)
        .filter(models.measurement_dataset_association.c.data_set_id == dataset_id)
        .filter(
            models.Measurement.type.in_(
                ["PNRD Flood - PNRD IV", "PNRD Flood - PNRD thresh", "PNRD Flood - PNRD Atten", "PNRD Flood - PNRD PCR", "PNRD Time Trace"]
            )
        )
        .with_entities(
            models.Measurement.id,
            models.Measurement.is_bad,
            models.Measurement.type,
            models.Measurement.test_meta["test_run"]["start_time"],
            models.Run.id,
            models.Analysis.id,
            models.Analysis.function_name,
        )
        .order_by(models.Measurement.id)
        .order_by(models.Analysis.timestamp)
        .all(),
        columns=["measurement_id", "is_bad", "measurement_type", "timestamp", "run_id", "analysis_id", "analysis_function"],
    )

    # take latest analysis for each measurement, ignoring analyses of wrong type
    df_ = (
        df_[df_.analysis_function == df_.measurement_type.apply(lambda row: MEASUREMENT_TYPE_MAP[row][0])]
        .groupby("measurement_id")
        .last()
        .drop(columns="analysis_function")
        .reset_index()
    )

    selected_row = df_.groupby(["run_id", "timestamp"]).agg({"measurement_id": list, "analysis_id": list}).iloc[0]

    mainfig, output = create_pnrd_summary_dashboard(
        measurement_ids=selected_row.measurement_id, analysis_ids=selected_row.analysis.id, target_rep_rate=target_rate
    )

    return AnalysisFunctionOutput(
        output=output.to_dict(),
        summary_plot=matplotlib_fig_to_png(mainfig),
        wafer_id=wafer_name,
        die_id=die_id,
        dataset_id=dataset_id,
        # meta=metadata,
    )
