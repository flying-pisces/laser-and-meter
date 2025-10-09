from typing import List, Optional
import colorcet as cc
import numpy as np
from numpy.linalg import lstsq
import pandas as pd
from sklearn.cluster import DBSCAN
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.constants import C_MPS, SIGNAL_WAVELENGTH_NM
from maskhub.analysis_functions.utils.resonances import fsr_from_resonances
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from matplotlib import pyplot as plt


FOM_TITLES = ["w", "r", "t", "n"]


class _OPCMError(Exception):
    pass


class _NoClusterError(_OPCMError):
    pass


class _DieNotCorrelatedError(_OPCMError):
    pass


class _NotEnoughClustersError(_OPCMError):
    pass


class _NotEnoughResonancesError(_OPCMError):
    pass


class _NoPeakFinderResultsError(_OPCMError):
    pass


class _ClusterR2ThresholdError(_OPCMError):
    pass


class _ClusterStdevThresholdError(_OPCMError):
    pass


class _ClusterMeanOffsetError(_OPCMError):
    pass


def opcm_sorted(
    die_id: int,
    run_id: Optional[int] = None,
    device_group_id: Optional[str] = None,
    layer: str = "WG350",
    model: str = "GF",
    fsr0_THz: tuple[float, float] = (
        0.8,
        1.0,
    ),  # TODO these do double duty as mode pickers. bad?
    lambda0_um: tuple[float, float] = (
        SIGNAL_WAVELENGTH_NM / 1e3,
        SIGNAL_WAVELENGTH_NM / 1e3,
    ),
    device_masks: Optional[list[str]] = None,
    ring_resonance_counts: Optional[tuple[int, int]] = None,
    disk_resonance_counts: Optional[tuple[int, int]] = None,
    min_wavelength_m: Optional[float] = None,
    max_wavelength_m: Optional[float] = None,
    ring_min_er_dB: Optional[float] = None,
    disk_min_er_dB: Optional[float] = None,
    ring_min_fsr_THz: Optional[float] = None,
    ring_max_fsr_THz: Optional[float] = None,
    disk_min_fsr_THz: Optional[float] = None,
    disk_max_fsr_THz: Optional[float] = None,
    inversion_matrix: Optional[list[list[float]]] = None,
    mode_r2_threshold: Optional[float] = 0.8,
    mode_eps: Optional[float] = 1.0,
    mode_min_samples: Optional[int] = 5,
    mode_stdev_threshold: Optional[float] = 1.0,
    min_ring_resonances: Optional[int] = 1,
    min_disk_resonances: Optional[int] = 1,
    ring_res_delta_THz: Optional[float] = None,
    disk_res_delta_THz: Optional[float] = None,
    ring_fsr_delta_THz: Optional[float] = None,
    disk_fsr_delta_THz: Optional[float] = None,
):
    """
    Calculate OPCM figures of merit based on mode index sorting.

    Args:
        die_id (int): Die id.
        run_id (int, optional): Run id to restrict results to. Defaults to None.
        device_group_id (str, optional): Device group id to restrict results to. Defaults to None.
        layer (str): Layer identifier. Defaults to 'WG350'.
        model (str): Model identifier. Defaults to 'GF'.
        fsr0_THz (tuple(float, float)): Reference FSR for ring, disk in THz. Defaults to (1.0, 1.0).
        lambda0_m (tuple(float, float)): Reference wavelength for ring, disk in m. Defaults to (1.55e-6, 1.55e-6).
        device_masks: (list(str), optional): Device name literals to filter out. Defaults to None.
        ring_resonance_counts (tuple(int, int), optional): Min/max number of ring resonances. Defaults to None.
        disk_resonance_counts (tuple(int, int), optional): Min/max number of disk resonances. Defaults to None.
        min_wavelength_m (float, optional): Minimum wavelength in m. Defaults to None.
        max_wavelength_m (float, optional): Maximum wavelength in m. Defaults to None.
        ring_min_er_dB (float, optional): Minimum ring ER in dB. Defaults to None.
        disk_min_er_dB (float, optional): Minimum disk ER in dB. Defaults to None.
        ring_min_fsr_THz (float, optional): Minimum ring FSR in THz. Defaults to None.
        ring_max_fsr_THz (float, optional): Maximum ring FSR in THz. Defaults to None.
        disk_min_fsr_THz (float, optional): Minimum disk FSR in THz. Defaults to None.
        disk_max_fsr_THz (float, optional): Maximum disk FSR in THz. Defaults to None.
        inversion_matrix (list(list(float), optional): Override inversion matrix. Defaults to None.
        mode_r2_threshold (float, optional): R^2 threshold for overlaid sorted modes. Defaults to 0.8.
        mode_eps (float, optional): DBSCAN epsilon for mode sorting. Defaults to 1.0.
        mode_min_samples (int, optional): DBSCAN min_samples for mode sorting. Defaults to 5.
        mode_stdev_threshold (float, optional): Standard deviation threshold for scaled clusters. Defaults to 1.0.
        min_ring_resonances (int, optional): Minimum number of ring resonances required. Defaults to 1.
        min_disk_resonances (int, optional): Minimum number of disk resonances required. Defaults to 1.
        ring_res_delta_THz (float, optional): Maximum deviation from target ring resonance mean. Defaults to None.
        disk_res_delta_THz (float, optional): Maximum deviation from target disk resonance mean. Defaults to None.
        ring_fsr_delta_THz (float, optional): Maximum deviation from target ring FSR mean. Defaults to None.
        disk_fsr_delta_THz (float, optional): Maximum deviation from target disk FSR mean. Defaults to None.

    Returns:
        The Analysis output given the die id, and optionally the run id and device group id.
        Metadata of the analysis including traceability information.

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'w': float, # waveguide width variation in um
                'r': float, # ring radius variation in um
                't': float, # waveguide thickness variation in um
                'n': float, # waveguide index variation
            }

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'teststation_id': int,          # Teststation id of tester
                'run_id': int,                  # Run id of measurements
                'wafer_id': int,                # Wafer id used in correlation
                'wafer_name': str,              # Wafer name
                'die_id': int,                  # Die id and x y coordinates
                'die_x': int,
                'die_y': int,
                'ring_fsr_THz': float,          # Die ring and disk FSR at signal wavelength
                'disk_fsr_THz': float,
                'ring_resonance_um': float,     # Die ring and disk chosen resonance
                'disk_resonance_um': float,
                'device_x_ring': float,         # x and y coordinates of the devices for wafer maps
                'device_y_ring': float,
                'device_x_disk': float,
                'device_y_disk': float,
                'wafer_mean_ring_res_THz'      # Wafer means of chosen ring/disk resonances/FSRs
                'wafer_mean_disk_res_THz'
                'wafer_mean_ring_res_um''
                'wafer_mean_disk_res_um'
                'wafer_mean_ring_fsr_THz'
                'wafer_mean_disk_fsr_THz'
                'wafer_ring_res_THz'            # All wafer ring/disk resonances/FSRs
                'wafer_disk_res_THz'
                'wafer_ring_fsr_THz'
                'wafer_disk_fsr_THz'
                'measurement_id_ring': int,     # Measurement id of the die's ring spectrum
                'measurement_id_disk': int,     # Measurement id of the die's disk spectrum
                'analysis_id_ring': int,        # Analysis id of the die's ring peak_finder
                'analysis_id_disk': int,        # Analysis id of the die's disk peak_finder
                'analysis_ids': list(int),      # All analysis ids associated with the FOMs
                'measurement_ids': list(int),   # All measurement ids associated with the FOMs
            }
    """
    mat_info = f"Die {die_id}, run {run_id}, device group {device_group_id}"

    df = _prepare_resonance_data(
        die_id,
        run_id,
        device_group_id,
        device_masks,
        ring_resonance_counts,
        disk_resonance_counts,
        min_wavelength_m,
        max_wavelength_m,
        ring_min_er_dB,
        disk_min_er_dB,
        ring_min_fsr_THz,
        ring_max_fsr_THz,
        disk_min_fsr_THz,
        disk_max_fsr_THz,
    )

    # work in THz to avoid nonlinear relation between wavelength and FSR
    df["ring_resonances_THz"] = df["wavelength_m_ring"].apply(
        lambda x: np.flip((C_MPS / np.array(x) * 1e-12))
    )
    df["disk_resonances_THz"] = df["wavelength_m_disk"].apply(
        lambda x: np.flip((C_MPS / np.array(x) * 1e-12))
    )
    df["ring_fsrs_THz"] = df["ring_resonances_THz"].apply(lambda x: np.diff(x))
    df["disk_fsrs_THz"] = df["disk_resonances_THz"].apply(lambda x: np.diff(x))
    # drop the first resonance to match length of resonance/fsr without NaN padding
    df["ring_resonances_THz"] = df["ring_resonances_THz"].apply(lambda x: x[1:])
    df["disk_resonances_THz"] = df["disk_resonances_THz"].apply(lambda x: x[1:])

    X_freq_ring = _construct_data_matrix_from_df(df, "ring_resonances_THz")
    X_freq_disk = _construct_data_matrix_from_df(df, "disk_resonances_THz")
    X_fsr_ring = _construct_data_matrix_from_df(df, "ring_fsrs_THz")
    X_fsr_disk = _construct_data_matrix_from_df(df, "disk_fsrs_THz")

    X_freq_ring_sorted, X_fsr_ring_sorted, r_cplt, r_r2plt = _sort_by_resonance_order(
        X_freq_ring,
        X_fsr_ring,
        r2_threshold=mode_r2_threshold,
        eps=mode_eps,
        min_samples=mode_min_samples,
        exception_boilerplate=mat_info,
    )
    X_freq_disk_sorted, X_fsr_disk_sorted, d_cplt, d_r2plt = _sort_by_resonance_order(
        X_freq_disk,
        X_fsr_disk,
        r2_threshold=mode_r2_threshold,
        eps=mode_eps,
        min_samples=mode_min_samples,
        osc_type="Disk",
        exception_boilerplate=mat_info,
    )

    supplementary_plots = {}
    supplementary_plots["ring_resonances_sorted"] = matplotlib_fig_to_png(
        _sorted_resonances_plot(
            X_freq_ring,
            X_fsr_ring,
            X_freq_ring_sorted,
            X_fsr_ring_sorted,
            mode_eps,
            mode_min_samples,
            mode_stdev_threshold,
        )
    )
    supplementary_plots["disk_resonances_sorted"] = matplotlib_fig_to_png(
        _sorted_resonances_plot(
            X_freq_disk,
            X_fsr_disk,
            X_freq_disk_sorted,
            X_fsr_disk_sorted,
            mode_eps,
            mode_min_samples,
            mode_stdev_threshold,
            osc_type="Disk",
        )
    )
    supplementary_plots["ring_r2_plot"] = r_r2plt
    supplementary_plots["disk_r2_plot"] = d_r2plt
    supplementary_plots["ring_cluster_plot"] = r_cplt
    supplementary_plots["disk_cluster_plot"] = d_cplt

    # find target resonance index

    target_ring_freq_THz = C_MPS / (lambda0_um[0] * 1e-6) * 1e-12
    target_disk_freq_THz = C_MPS / (lambda0_um[1] * 1e-6) * 1e-12

    ring_target = np.array([target_ring_freq_THz, fsr0_THz[0]])
    disk_target = np.array([target_disk_freq_THz, fsr0_THz[1]])

    # reshape the ring data for scaling both axes simultaneously
    ring_df = []
    ring_mode = []
    for i in range(X_freq_ring_sorted.shape[0]):
        for j in range(X_freq_ring_sorted.shape[1]):
            if not np.isnan(X_freq_ring_sorted[i, j]):
                ring_df.append((X_freq_ring_sorted[i, j], X_fsr_ring_sorted[i, j]))
                ring_mode.append(j)
    ring_df = pd.DataFrame(ring_df, columns=["res", "fsr"])
    ring_mode = pd.Series(ring_mode)

    # scale ring freq and fsr together
    ring_scaler = StandardScaler()
    ring_scaled = ring_scaler.fit_transform(ring_df.values)
    # scale target freq and fsr
    scaled_ring_target = ring_scaler.transform(ring_target.reshape(1, -1))[0]
    # calculate the distance from each mode's mean to the target
    ring_dist = {
        k: ((ring_scaled[ring_mode == k].mean(axis=0) - scaled_ring_target) ** 2).sum()
        ** 0.5
        for k in set(ring_mode)
    }
    # pick the mode closest to the target
    ring_target_idx = min(ring_dist, key=ring_dist.get)

    # same for disk
    disk_df = []
    disk_mode = []
    for i in range(X_freq_disk_sorted.shape[0]):
        for j in range(X_freq_disk_sorted.shape[1]):
            if not np.isnan(X_freq_disk_sorted[i, j]):
                disk_df.append((X_freq_disk_sorted[i, j], X_fsr_disk_sorted[i, j]))
                disk_mode.append(j)
    disk_df = pd.DataFrame(disk_df, columns=["res", "fsr"])
    disk_mode = pd.Series(disk_mode)

    disk_scaler = StandardScaler()
    disk_scaled = disk_scaler.fit_transform(disk_df.values)
    scaled_disk_target = disk_scaler.transform(disk_target.reshape(1, -1))[0]
    disk_dist = {
        k: ((disk_scaled[disk_mode == k].mean(axis=0) - scaled_disk_target) ** 2).sum()
        ** 0.5
        for k in set(disk_mode)
    }
    disk_target_idx = min(disk_dist, key=disk_dist.get)

    df["ring_resonance_THz"] = X_freq_ring_sorted[:, ring_target_idx]
    df["disk_resonance_THz"] = X_freq_disk_sorted[:, disk_target_idx]
    df["ring_resonance_um"] = (
        C_MPS / (X_freq_ring_sorted[:, ring_target_idx] * 1e12) * 1e6
    )
    df["disk_resonance_um"] = (
        C_MPS / (X_freq_disk_sorted[:, disk_target_idx] * 1e12) * 1e6
    )
    df["ring_fsr_THz"] = X_fsr_ring_sorted[:, ring_target_idx]
    df["disk_fsr_THz"] = X_fsr_disk_sorted[:, disk_target_idx]

    # raise on cluster with too few resonances
    if len(df["ring_resonance_um"].dropna()) < min_ring_resonances:
        raise _NotEnoughResonancesError(f"Not enough ring resonances. {mat_info}")
    if len(df["disk_resonance_um"].dropna()) < min_disk_resonances:
        raise _NotEnoughResonancesError(f"Not enough disk resonances. {mat_info}")

    # raise on cluster mean too far from target
    if (
        ring_res_delta_THz
        and df["ring_resonance_THz"].mean() - target_ring_freq_THz > ring_res_delta_THz
    ):
        raise _ClusterMeanOffsetError(
            f"Ring resonance mean too far from target. {mat_info}"
        )
    if (
        disk_res_delta_THz
        and df["disk_resonance_THz"].mean() - target_disk_freq_THz > disk_res_delta_THz
    ):
        raise _ClusterMeanOffsetError(
            f"Disk resonance mean too far from target. {mat_info}"
        )
    if (
        ring_fsr_delta_THz
        and df["ring_fsr_THz"].mean() - fsr0_THz[0] > ring_fsr_delta_THz
    ):
        raise _ClusterMeanOffsetError(f"Ring FSR mean too far from target. {mat_info}")
    if (
        disk_fsr_delta_THz
        and df["disk_fsr_THz"].mean() - fsr0_THz[1] > disk_fsr_delta_THz
    ):
        raise _ClusterMeanOffsetError(f"Disk FSR mean too far from target. {mat_info}")

    summary_plot = matplotlib_fig_to_png(
        _sorted_summary_plot(
            ring_df,
            disk_df,
            ring_mode,
            disk_mode,
            ring_target_idx,
            disk_target_idx,
            device_group_id,
            df.wafer_name.unique()[0],
            run_id,
            ring_target,
            disk_target,
        )
    )

    # calculate the OPCM FOMs
    opcm_df = _calculate_opcm(df, layer, model, lambda0_um, fsr0_THz,
                              inversion_matrix=inversion_matrix)
    df = pd.concat([df, opcm_df], axis=1)

    if len(df.query("die_id == @die_id")) == 0:
        raise _DieNotCorrelatedError(f"Die {die_id} has no resonance.")

    output = dict(zip(FOM_TITLES, df.query("die_id == @die_id")[FOM_TITLES].values[0]))
    output = {k: float(v) for k, v in output.items()}

    meta_keys = [
        "teststation_id",
        "run_id",
        "wafer_id",
        "wafer_name",
        "die_id",
        "die_x",
        "die_y",
        "ring_fsr_THz",
        "disk_fsr_THz",
        "ring_resonance_um",
        "disk_resonance_um",
        "device_x_ring",
        "device_y_ring",
        "device_x_disk",
        "device_y_disk",
        "measurement_id_ring",
        "measurement_id_disk",
        "analysis_id_ring",
        "analysis_id_disk",
    ]
    meta = dict(zip(meta_keys, df.query("die_id == @die_id")[meta_keys].values[0]))
    meta["analysis_ids"] = [meta["analysis_id_ring"], meta["analysis_id_disk"]]
    meta["measurement_ids"] = [meta["measurement_id_ring"], meta["measurement_id_disk"]]
    meta["wafer_mean_ring_res_THz"] = float(df["ring_resonance_THz"].mean())
    meta["wafer_mean_disk_res_THz"] = float(df["disk_resonance_THz"].mean())
    meta["wafer_mean_ring_res_um"] = C_MPS / meta["wafer_mean_ring_res_THz"] * 1e-6
    meta["wafer_mean_disk_res_um"] = C_MPS / meta["wafer_mean_disk_res_THz"] * 1e-6
    meta["wafer_mean_ring_fsr_THz"] = float(df["ring_fsr_THz"].mean())
    meta["wafer_mean_disk_fsr_THz"] = float(df["disk_fsr_THz"].mean())
    meta["wafer_ring_res_THz"] = df["ring_resonance_THz"].to_list()
    meta["wafer_disk_res_THz"] = df["disk_resonance_THz"].to_list()
    meta["wafer_ring_fsr_THz"] = df["ring_fsr_THz"].to_list()
    meta["wafer_disk_fsr_THz"] = df["disk_fsr_THz"].to_list()

    return AnalysisFunctionOutput(
        output=output,
        meta=meta,
        summary_plot=summary_plot,
        supplementary_plots=supplementary_plots,
        die_id=die_id,
    )


default_parameters = {
    '200mm': {
            'fsr0_THz': [0.8077561782183624, 1.0081413316008851],
            'lambda0_um': [1.56259704, 1.55853615],
            'fsr_ref_THz': [0.8077561782183624, 1.0081413316008851],  # WG2 center die
            'lambda_ref_um': [1.56259704, 1.55853615],
            # 'fsr_ref_THz': [0.8924607276892728, 1.182416255306696],  # WY800 LGT
            # 'lambda_ref_um': [1.5634903333333332, 1.5702976666666666],  # WY800 LGT
            'ring_angle': -0.848230016469244,
            'disk_angle': -0.879645943005142,
            'ring_curvature': 5,
            'disk_curvature': 5,
            'ring_min_fsr_THz': 0.795,
            'ring_max_fsr_THz': 0.824,
            'disk_min_fsr_THz': 0.995,
            'disk_max_fsr_THz': 1.024,
    },
    '300mm': {
         'fsr0_THz': [0.798117, 0.994912],
         'lambda0_um': [1.5608, 1.56574],
         'fsr_ref_THz': [0.7978280663684317, 0.9944032652071193],  # WG2 center die
         'lambda_ref_um': [1.5599611428571427, 1.566007714285714],
         'ring_angle': -0.785398,
         'disk_angle': -0.785398,
         'ring_curvature': 0,
         'disk_curvature': 0,
         'ring_min_fsr_THz': 0.79,
         'ring_max_fsr_THz': 0.826,
         'disk_min_fsr_THz': 0.986,
         'disk_max_fsr_THz': 1.02,
    }
}


def opcm_poly(
    die_id: int,
    run_id: Optional[int] = None,
    device_group_id: Optional[str] = None,
    layer: str = "WG350",
    model: str = "Default",
    model_dc: str = "1p1um",
    fsr0_THz: tuple[float, float] = None,
    lambda0_um: tuple[float, float] = None,
    fsr_ref_THz: tuple[float, float] = None,
    lambda_ref_um: tuple[float, float] = None,
    cross_power_ref: float = None,
    ring_angle: Optional[float] = None,
    disk_angle: Optional[float] = None,
    ring_curvature: Optional[float] = None,
    disk_curvature: Optional[float] = None,
    ring_min_fsr_THz: Optional[float] = None,
    ring_max_fsr_THz: Optional[float] = None,
    disk_min_fsr_THz: Optional[float] = None,
    disk_max_fsr_THz: Optional[float] = None,
    ring_min_er_dB: Optional[float] = None,
    disk_min_er_dB: Optional[float] = None,
    device_masks: Optional[list[str]] = None,
    ring_resonance_counts: Optional[tuple[int, int]] = None,
    disk_resonance_counts: Optional[tuple[int, int]] = None,
    min_wavelength_m: Optional[float] = 1.505e-06,
    max_wavelength_m: Optional[float] = 1.595e-06,
):
    """
    Calculate OPCM figures of merit based on fixed (standard) resonance correlation.

    Args:
        die_id (int): Die id.
        run_id (int, optional): Run id to restrict results to. Defaults to None.
        device_group_id (str, optional): Device group id to restrict results to. Defaults to None.
        layer (str): Layer identifier. Defaults to 'WG350'.
        model (str): Model identifier. Defaults to 'GF'.
        model_dc (str): Model identifier for the directional coupler. Defaults to '1p1um'.
        fsr0_THz (tuple(float, float)): Center FSR for ring, disk in THz. Defaults to (0.807756, 1.00814) for 200mm.
        lambda0_m (tuple(float, float)): Center wavelength for ring, disk in m. Defaults to (1.5626, 1.55854).
        fsr_ref_THz (tuple(float, float)): Reference FSR for ring, disk in THz. Defaults to (0.807756, 1.00814).
        lambda_ref_m (tuple(float, float)): Reference wavelength for ring, disk in m. Defaults to (1.5626, 1.55854).
        cross_power_ref (float): Cross power reference for the directional coupler. Defaults to 0.5211708729189118 for 1p1um.
        ring_angle (float): Angle corresponding to the first-order of derivative of the ring reference curve at
        fsr0_THz and lambda0_m.
        disk_angle (float): Angle corresponding to the first-order derivative of the disk reference curve at
        fsr0_THz and lambda0_m.
        ring_curvature (float): Second order derivative of the ring reference curve at the fsr0_THz and lambda0_m.
        disk_curvature (float): Second order derivative of the disk reference curve at the fsr0_THz and lambda0_m.
        ring_min_fsr_THz (float, optional): Minimum ring FSR in THz. Defaults to None.
        ring_max_fsr_THz (float, optional): Maximum ring FSR in THz. Defaults to None.
        disk_min_fsr_THz (float, optional): Minimum disk FSR in THz. Defaults to None.
        disk_max_fsr_THz (float, optional): Maximum disk FSR in THz. Defaults to None.
        ring_min_er_dB (float, optional): Minimum ring ER in dB. Defaults to None.
        disk_min_er_dB (float, optional): Minimum disk ER in dB. Defaults to None.
        device_masks: (list(str), optional): Device name literals to filter out. Defaults to None.
        ring_resonance_counts (tuple(int, int), optional): Min/max number of ring resonances. Defaults to None.
        disk_resonance_counts (tuple(int, int), optional): Min/max number of disk resonances. Defaults to None.
        min_wavelength_m (float, optional): Minimum wavelength in m. Defaults to 1.505e-6m.
        max_wavelength_m (float, optional): Maximum wavelength in m. Defaults to 1.595e-6m.

    Returns:
        The Analysis output given the die id, and optionally the run id and device group id.
        Metadata of the analysis including traceability information.

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'w': float, # waveguide width variation in um
                'r': float, # ring radius variation in um
                't': float, # waveguide thickness variation in um
                'n': float, # waveguide index variation
                'g': float, # gap variation in um
            }

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'teststation_id': int,          # Teststation id of tester
                'run_id': int,                  # Run id of measurements
                'wafer_id': int,                # Wafer id used in correlation
                'wafer_name': str,              # Wafer name
                'die_id': int,                  # Die id and x y coordinates
                'die_x': int,
                'die_y': int,
                'ring_fsr_THz': float,          # Die ring and disk FSR at signal wavelength
                'disk_fsr_THz': float,
                'ring_resonance_um': float,     # Die ring and disk chosen resonance
                'disk_resonance_um': float,
                'device_x_ring': float,         # x and y coordinates of the devices for wafer maps
                'device_y_ring': float,
                'device_x_disk': float,
                'device_y_disk': float,
                'measurement_id_ring': int,     # Measurement id of the die's ring spectrum
                'measurement_id_disk': int,     # Measurement id of the die's disk spectrum
                'analysis_id_ring': int,        # Analysis id of the die's ring peak_finder
                'analysis_id_disk': int,        # Analysis id of the die's disk peak_finder
                'analysis_ids': list(int),      # All analysis ids associated with the FOMs
                'measurement_ids': list(int),   # All measurement ids associated with the FOMs
            }
    """

    wafer_size = _query_wafer_size(die_id)
    params = default_parameters[wafer_size]

    fsr0_THz = fsr0_THz if fsr0_THz is not None else params.get('fsr0_THz')
    lambda0_um = lambda0_um if lambda0_um is not None else params.get('lambda0_um')
    fsr_ref_THz = fsr_ref_THz if fsr_ref_THz is not None else params.get('fsr_ref_THz')
    lambda_ref_um = lambda_ref_um if lambda_ref_um is not None else params.get('lambda_ref_um')
    cross_power_ref = (cross_power_ref if cross_power_ref is not None else
                       0.5211708729189118 if model_dc == '1p1um' else 0.46139576895418216)
    ring_angle = ring_angle if ring_angle is not None else params.get('ring_angle')
    disk_angle = disk_angle if disk_angle is not None else params.get('disk_angle')
    ring_curvature = ring_curvature if ring_curvature is not None else params.get('ring_curvature')
    disk_curvature = disk_curvature if disk_curvature is not None else params.get('disk_curvature')
    ring_min_fsr_THz = ring_min_fsr_THz if ring_min_fsr_THz is not None else params.get('ring_min_fsr_THz')
    ring_max_fsr_THz = ring_max_fsr_THz if ring_max_fsr_THz is not None else params.get('ring_max_fsr_THz')
    disk_min_fsr_THz = disk_min_fsr_THz if disk_min_fsr_THz is not None else params.get('disk_min_fsr_THz')
    disk_max_fsr_THz = disk_max_fsr_THz if disk_max_fsr_THz is not None else params.get('disk_max_fsr_THz')

    df = _prepare_resonance_data(
        die_id,
        run_id,
        device_group_id,
        device_masks,
        ring_resonance_counts,
        disk_resonance_counts,
        min_wavelength_m,
        max_wavelength_m,
        ring_min_er_dB,
        disk_min_er_dB,
        ring_min_fsr_THz,
        ring_max_fsr_THz,
        disk_min_fsr_THz,
        disk_max_fsr_THz,
    )

    def ring_poly(wl_m):
        return (fsr0_THz[0] +
                1 / np.tan(ring_angle) * ((np.asarray(wl_m) - lambda0_um[0])
                                          - ring_curvature * (np.asarray(wl_m) - lambda0_um[0]) ** 2))

    def disk_poly(wl_m):
        return (fsr0_THz[1] +
                1 / np.tan(disk_angle) * ((np.asarray(wl_m) - lambda0_um[1])
                                          - disk_curvature * (np.asarray(wl_m) - lambda0_um[1]) ** 2))

    df["ring_resonance_um"] = df.apply(
        lambda row: _closest_resonance_um(row.wavelength_m_ring, row.ring_fsr_THz, ring_poly, lambda0_um[0],
                                          ring_angle), axis=1
    )

    df["disk_resonance_um"] = df.apply(
        lambda row: _closest_resonance_um(row.wavelength_m_disk, row.disk_fsr_THz, disk_poly, lambda0_um[1],
                                          disk_angle), axis=1
    )

    summary_plot = matplotlib_fig_to_png(
        _poly_summary_plot(
            df,
            ring_poly,
            disk_poly,
            device_group_id,
            df.wafer_name.unique()[0],
            run_id,
        )
    )

    df2 = _prepare_cross_power_data(
        die_id,
        run_id,
        device_group_id,
        device_masks,
    )

    if df2 is not None:
        cols_to_drop = ['teststation_id', 'run_id', 'wafer_id', 'wafer_name', 'die_x', 'die_y']
        merge_by = ['die_id', 'device_group_name']
        df = df.merge(df2.drop(columns=cols_to_drop), on=merge_by, how='inner')
        gap_analysis = True
    else:
        gap_analysis = False

    opcm_df = _calculate_opcm(df, layer, model, lambda_ref_um, fsr_ref_THz,
                              model_dc=model_dc, xpwr0=cross_power_ref, gap_analysis=gap_analysis)
    df = df.reset_index(drop=True)
    opcm_df = opcm_df.reset_index(drop=True)
    df = pd.concat([df, opcm_df], axis=1)

    if len(df.query("die_id == @die_id")) == 0:
        raise _DieNotCorrelatedError(f"Die {die_id} has no resonance.")

    fom_titles = FOM_TITLES + ['g'] if gap_analysis else FOM_TITLES
    output = dict(zip(fom_titles, df.query("die_id == @die_id")[fom_titles].values[0]))

    meta_keys = [
        "teststation_id",
        "run_id",
        "wafer_id",
        "wafer_name",
        "die_id",
        "die_x",
        "die_y",
        "ring_fsr_THz",
        "disk_fsr_THz",
        "ring_resonance_um",
        "disk_resonance_um",
        "device_x_ring",
        "device_y_ring",
        "device_x_disk",
        "device_y_disk",
        "measurement_id_ring",
        "measurement_id_disk",
        "analysis_id_ring",
        "analysis_id_disk",
    ]
    meta = dict(zip(meta_keys, df.query("die_id == @die_id")[meta_keys].values[0]))
    meta["analysis_ids"] = [meta["analysis_id_ring"], meta["analysis_id_disk"]]
    meta["measurement_ids"] = [meta["measurement_id_ring"], meta["measurement_id_disk"]]

    return AnalysisFunctionOutput(
        output={key: float(val) for key, val in output.items()},
        meta=meta,
        summary_plot=summary_plot,
        supplementary_plots=None,
        die_id=die_id,
    )


def _construct_data_matrix_from_df(df, key):
    n_features = []

    for idx, row in df.iterrows():
        n_features.append(len(row[key]))

    n_max = np.min(n_features)

    X_list = []

    for idx, row in df.iterrows():
        X_list.append([y for y in row[key][:n_max].tolist()])

    return np.array(X_list)


def _padded_row_roll(a, r):
    w = a.shape[1]
    lpad = 0
    rpad = 0
    for i, s in enumerate(r):
        if s == 0:
            continue
        elif s > 0:
            n = (~np.isnan(a[i, w - s : w])).sum()
            rpad = max(rpad, n)
        elif s < 0:
            n = (~np.isnan(a[i, 0:-s])).sum()
            lpad = max(lpad, n)
    a = np.pad(a, ((0, 0), (lpad, rpad)), "constant", constant_values=np.nan)
    r = np.array(r).astype(np.int64)
    rows, column_indices = np.ogrid[: a.shape[0], : a.shape[1]]
    r[r < 0] += a.shape[1]
    column_indices = column_indices - r[:, np.newaxis]
    return a[rows, column_indices]


def _sort_by_resonance_order(
    X_res,
    X_fsr,
    r2_threshold=0.8,
    eps=1,
    min_samples=5,
    stdev_threshold=1,
    osc_type="Ring",
    exception_boilerplate="",
):
    scaler_res = StandardScaler()
    scaler_fsr = StandardScaler()
    l_res = scaler_res.fit_transform(X_res)
    l_fsr = scaler_fsr.fit_transform(X_fsr)
    nan_cols = np.any(np.isnan(l_res), axis=0)
    l_res = l_res[:, ~nan_cols]
    l_fsr = l_fsr[:, ~nan_cols]

    # taking the first principal component reduces features to a single number per sample,
    # avoiding the impact of outliers and the need to truncate so each sample has the same number of points
    pca_res = PCA(n_components=1)
    pca_fsr = PCA(n_components=1)
    pca_res.fit(l_res)
    pca_fsr.fit(l_fsr)
    l_res = l_res @ pca_res.components_.T
    l_fsr = l_fsr @ pca_fsr.components_.T

    # projection onto these coordinates makes everything horizontal lines,
    # so we can work in just the y dimension
    x = l_res
    y = l_fsr - l_res

    X = np.array([x, y]).T[0]
    db = DBSCAN(eps=eps, min_samples=min_samples).fit(X)
    labels = db.labels_
    unique_labels = set(labels)
    core_samples_mask = np.zeros_like(labels, dtype=bool)
    core_samples_mask[db.core_sample_indices_] = True

    cluster_props = {}
    for k in unique_labels:
        if k == -1:
            continue

        fraction = (labels == k).sum() / labels.size

        _c_x, c_y = X[labels == k].T

        c_scaler_y = StandardScaler()
        c_scaler_y.fit(c_y.reshape(-1, 1))

        y_stdev = float(c_scaler_y.var_**0.5)
        y_mean = float(c_scaler_y.mean_)

        if y_stdev > stdev_threshold:
            raise _ClusterStdevThresholdError(
                f"Cluster {k} has stdev = {y_stdev} > {stdev_threshold}. {exception_boilerplate}"
            )

        cluster_props[int(k)] = {
            "fraction": float(fraction),
            "count": int((labels == k).sum()),
            "y_mean": y_mean,
            "y_stdev": y_stdev,
        }

    r = np.zeros_like(labels)
    cluster_orders = {k: cluster_props[k]["y_mean"] for k in cluster_props if k != -1}
    shift = 0
    while cluster_orders:
        min_cluster = min(cluster_orders, key=cluster_orders.get)
        del cluster_orders[min_cluster]
        if min_cluster == -1:
            continue
        r[labels == min_cluster] = shift
        shift += 1

    cluster_plot = matplotlib_fig_to_png(
        _plot_cluster_histogram(
            X,
            labels,
            cluster_props,
            stdev_threshold,
            osc_type,
        )
    )

    X_res_sorted = X_res.copy()
    X_fsr_sorted = X_fsr.copy()
    X_res_sorted[labels == -1] = np.nan
    X_fsr_sorted[labels == -1] = np.nan
    X_res_sorted = _padded_row_roll(X_res_sorted, -r)
    X_fsr_sorted = _padded_row_roll(X_fsr_sorted, -r)

    scaler_res_final = StandardScaler()
    scaler_fsr_final = StandardScaler()
    l_res = scaler_res_final.fit_transform(X_res_sorted)
    l_fsr = scaler_fsr_final.fit_transform(X_fsr_sorted)

    x = l_fsr.reshape(-1, 1)
    x = x[~np.isnan(x)].reshape(-1, 1)
    y = l_res.reshape(-1, 1)
    y = y[~np.isnan(y)].reshape(-1, 1)
    reg = lstsq(x, y)
    r2 = 1 - reg[1][0] / (y.T @ y)[0][0]
    if r2 < r2_threshold:
        raise _ClusterR2ThresholdError(
            f"Sorting failed: R^2 = {r2} < {r2_threshold}. {exception_boilerplate}"
        )

    r2_plot = matplotlib_fig_to_png(
        _plot_sorted_r2(x, y, r2, r2_threshold, osc_type=osc_type)
    )

    return X_res_sorted, X_fsr_sorted, cluster_plot, r2_plot


def _prepare_resonance_data(
    die_id: int,
    run_id: Optional[int] = None,
    device_group_id: Optional[str] = None,
    device_masks: Optional[list[str]] = None,
    ring_resonance_counts: Optional[tuple[int, int]] = None,
    disk_resonance_counts: Optional[tuple[int, int]] = None,
    min_wavelength_m: Optional[float] = None,
    max_wavelength_m: Optional[float] = None,
    ring_min_er_dB: Optional[float] = None,
    disk_min_er_dB: Optional[float] = None,
    ring_min_fsr_THz: Optional[float] = None,
    ring_max_fsr_THz: Optional[float] = None,
    disk_min_fsr_THz: Optional[float] = None,
    disk_max_fsr_THz: Optional[float] = None,
):
    # Query peak_finder results and context
    df = _query_peak_finder_results(
        die_id,
        run_id,
        device_group_id,
        device_masks,
    )
    # Select the correct io port for each device
    df = _select_io(df)

    # Associate devices with OPCM device type
    df = _add_device_type(df)

    # Drop peaks outside wavelength min/max
    df = _limit_wavelengths(df, min_wavelength_m, max_wavelength_m)

    # Pivot on device type to get OPCM data
    df = _pivot_to_opcm(df)

    # Drop peaks below minimum ER
    df = _limit_er(df, ring_min_er_dB, disk_min_er_dB)

    # Drop devices with abnormal number of resonances
    _drop_abnormal_devices(df, ring_resonance_counts, disk_resonance_counts)

    # Calculate FSR at signal wavelength and scale resonances to nm
    _calculate_fsr_THz(df)

    # Drop peaks outside FSR min/max
    df = _limit_fsr(
        df, ring_min_fsr_THz, ring_max_fsr_THz, disk_min_fsr_THz, disk_max_fsr_THz
    )

    return df


def _prepare_cross_power_data(
        die_id: int,
        run_id: Optional[int] = None,
        device_group_id: Optional[str] = None,
        device_masks: Optional[list[str]] = None,
):
    df = _query_standalone_splitter_2x2_results(
        die_id,
        run_id,
        device_group_id=device_group_id,
        device_masks=device_masks,
    )
    if df is None:
        return None

    # df = _select_io(df)
    df = _add_device_type(df)
    # df = _limit_wavelengths(df, min_wavelength_m, max_wavelength_m)

    def _pivot_to_opcm(df):
        # override global _pivot_to_opcm
        values = [
            "measurement_id",
            "analysis_id",
            "device_x",
            "device_y",
            "coeffs_cross_power_fraction",
            "signal_cross_power_fraction",
        ]
        index_excludes = values + ["device_type", "device_name"]
        df1 = df.pivot(
            index=[x for x in df.columns if x not in index_excludes],
            columns="device_type",
            values=values,
        )
        df1.columns = df1.columns.to_series().apply(lambda x: "_".join(x))
        df1.dropna(inplace=True)
        df1.reset_index(inplace=True)
        return df1
    df = _pivot_to_opcm(df)

    return df


def _closest_resonance(wavelength_m, target_wl_um):
    return wavelength_m[np.argmin(np.abs(wavelength_m - target_wl_um * 1e-6))] * 1e6


def _closest_resonance_um(wavelength_m, fsr_THz, correlation_function, lambda_um, angle):
    wavelength_um_selected = wavelength_m[np.argmin(abs(correlation_function(np.asarray(wavelength_m) * 1e6) - fsr_THz))] * 1e6
    fsr_THz_correlated = correlation_function(wavelength_um_selected)
    delta_lambda_um = abs((fsr_THz_correlated - fsr_THz) * np.tan(angle))
    fsr_um = lambda_um ** 2 / C_MPS * fsr_THz * 1e6
    if delta_lambda_um < 0.45 * fsr_um:
        return wavelength_um_selected
    else:
        return None


def _mode_selection(
    die_id: int,
    run_id: Optional[int] = None,
    device_group_id: Optional[str] = None,
    lambda0_um: tuple[float, float] = (
        SIGNAL_WAVELENGTH_NM / 1e3,
        SIGNAL_WAVELENGTH_NM / 1e3,
    ),
    ring_eps: Optional[float] = None,
    disk_eps: Optional[float] = None,
    ring_min_samples: int = 5,
    disk_min_samples: int = 5,
    device_masks: Optional[list[str]] = None,
    ring_resonance_counts: Optional[tuple[int, int]] = None,
    disk_resonance_counts: Optional[tuple[int, int]] = None,
    ring_min_clusters: Optional[int] = None,
    disk_min_clusters: Optional[int] = None,
    min_wavelength_m: Optional[float] = None,
    max_wavelength_m: Optional[float] = None,
    ring_min_er_dB: Optional[float] = None,
    disk_min_er_dB: Optional[float] = None,
):
    """
    Perform mode selection and generate DBSCAN plots.

    Use this for exploratory analysis of tuning parameters.
    """
    df = _prepare_resonance_data(
        die_id,
        run_id,
        device_group_id,
        device_masks,
        ring_resonance_counts,
        disk_resonance_counts,
        min_wavelength_m,
        max_wavelength_m,
        ring_min_er_dB,
        disk_min_er_dB,
    )

    # Select a length scale for DBSCAN.
    #
    # Resonances are in um. Here we speak of the spacing between resonances (in um) separately
    # from FSR. By "FSR" we mean specifically "the interpolated FSR (in THz) at the signal
    # wavelength". By converting resonances to um, we obtain dimensionless magnitudes of resonance
    # and FSR both near unity, so we can use a clustering algorithm to identify an individual mode
    # across the entire wafer for a given device group
    #
    # Typically, the spacing between resonance modes is ~0.005 um, while the spacing of FSRs is <0.001.
    # Though usually much smaller, 0.001 is a reasonable scale of the occasional "gaps" between more
    # dense FSR spacing that appear in real data. Thus, individual modes are clustered nearer to
    # each other than they are to adjacent modes. Because we do not know a priori how many modes are
    # visible in the bandwidth of the spectrum, we use DBSCAN instead of e.g. k-means.
    #
    # NOTE: If the resonance spacing is too narrow or noise increases, consider making
    # fsr_fraction configurable, or apply a scale factor to FSRs for the purposes of DBSCAN.
    fsr_fraction = 0.5
    ring_eps = ring_eps or df.fsr_m_ring.apply(np.nanmean).mean() * 1e6 * fsr_fraction
    disk_eps = disk_eps or df.fsr_m_disk.apply(np.nanmean).mean() * 1e6 * fsr_fraction
    # Correlate resonances
    try:
        die_row = df.query("die_id == @die_id").index.values[0]
    except IndexError:
        raise _DieNotCorrelatedError(f"Die {die_id} not found in results")
    corr = _correlate_resonances(
        df,
        ring_eps,
        disk_eps,
        ring_min_samples,
        disk_min_samples,
        ring_min_clusters,
        disk_min_clusters,
        lambda0_um,
        die_row,
        device_group_id,
    )

    return df, corr


def _correlate_resonances(
    df,
    ring_eps,
    disk_eps,
    ring_min_samples,
    disk_min_samples,
    ring_min_clusters,
    disk_min_clusters,
    lambda0_um,
    die_row,
    device_group_id,
):
    ring_res = []
    ring_fsr = []
    ring_id = []
    ring_mask = []
    disk_res = []
    disk_fsr = []
    disk_id = []
    disk_mask = []
    for i, row in df.iterrows():
        for res in row.wavelength_m_ring:
            ring_res.append(res * 1e6)
            ring_fsr.append(row.ring_fsr_THz)
            ring_id.append(i)
            ring_mask.append(i == die_row)
        for res in row.wavelength_m_disk:
            disk_res.append(res * 1e6)
            disk_fsr.append(row.disk_fsr_THz)
            disk_id.append(i)
            disk_mask.append(i == die_row)
    X_ring = np.array([ring_fsr, ring_res]).T
    X_disk = np.array([disk_fsr, disk_res]).T
    db_ring = DBSCAN(eps=ring_eps, min_samples=ring_min_samples).fit(X_ring)
    db_disk = DBSCAN(eps=disk_eps, min_samples=disk_min_samples).fit(X_disk)
    labels_ring = db_ring.labels_
    labels_disk = db_disk.labels_
    clusters_ring = len(set(labels_ring)) - (1 if -1 in labels_ring else 0)
    clusters_disk = len(set(labels_disk)) - (1 if -1 in labels_disk else 0)
    if ring_min_clusters and clusters_ring < ring_min_clusters:
        raise _NotEnoughClustersError(
            f"Not enough ring clusters ({clusters_ring} < {ring_min_clusters})"
        )
    if disk_min_clusters and clusters_disk < disk_min_clusters:
        raise _NotEnoughClustersError(
            f"Not enough disk clusters ({clusters_disk} < {disk_min_clusters})"
        )
    noise_ring = list(labels_ring).count(-1)
    noise_disk = list(labels_disk).count(-1)
    ring_id = np.array(ring_id)
    disk_id = np.array(disk_id)
    ring_mask = np.array(ring_mask)
    disk_mask = np.array(disk_mask)

    ring_cluster_mean = {}
    disk_cluster_mean = {}
    for k in set(labels_ring):
        cluster = X_ring[labels_ring == k]
        ring_cluster_mean[k] = cluster[:, 1].mean()
    for k in set(labels_disk):
        cluster = X_disk[labels_disk == k]
        disk_cluster_mean[k] = cluster[:, 1].mean()

    ring_resonance_mean, disk_resonance_mean = lambda0_um
    ring_diffs = {
        k: abs(ring_cluster_mean[k] - ring_resonance_mean)
        for k in ring_cluster_mean
        if k != -1
    }
    disk_diffs = {
        k: abs(disk_cluster_mean[k] - disk_resonance_mean)
        for k in disk_cluster_mean
        if k != -1
    }
    try:
        ring_cluster_i = min(ring_diffs, key=ring_diffs.get)
        disk_cluster_i = min(disk_diffs, key=disk_diffs.get)
    except ValueError:
        raise _NoClusterError("No cluster found for die")

    ring_chosen_resonances = X_ring[labels_ring == ring_cluster_i][:, 1]
    ring_row_ids = ring_id[labels_ring == ring_cluster_i]
    disk_chosen_resonances = X_disk[labels_disk == disk_cluster_i][:, 1]
    disk_row_ids = disk_id[labels_disk == disk_cluster_i]

    chosen_ring = pd.DataFrame(
        {
            "ring_resonance_um": ring_chosen_resonances,
            "row_id": ring_row_ids,
        }
    )
    chosen_disk = pd.DataFrame(
        {
            "disk_resonance_um": disk_chosen_resonances,
            "row_id": disk_row_ids,
        }
    )
    chosen_df = chosen_ring.merge(
        chosen_disk,
        how="inner",
        on="row_id",
    )

    summary_plot = _summary_plot(
        X_ring,
        labels_ring,
        ring_cluster_i,
        X_disk,
        labels_disk,
        disk_cluster_i,
        df,
        die_row,
        ring_mask,
        disk_mask,
        device_group_id,
    )

    ring_dbscan_plot = _dbscan_supp_plot(
        X_ring,
        db_ring,
        labels_ring,
        clusters_ring,
        noise_ring,
        ring_cluster_i,
        title_prefix="Ring",
    )
    disk_dbscan_plot = _dbscan_supp_plot(
        X_disk,
        db_disk,
        labels_disk,
        clusters_disk,
        noise_disk,
        disk_cluster_i,
        title_prefix="Disk",
    )

    chosen = {
        "df": chosen_df,
        "summary_plot": summary_plot,
        "ring_dbscan_plot": ring_dbscan_plot,
        "disk_dbscan_plot": disk_dbscan_plot,
        "num_clusters_ring": clusters_ring,
        "num_clusters_disk": clusters_disk,
    }

    return chosen


def _calculate_opcm(df, layer, model, lambda0_um, fsr0_THz,
                    model_dc=None, xpwr0=None, gap_analysis=False,
                    inversion_matrix=None, dc_sensitivity=None):
    opcm_results = []
    if inversion_matrix:
        v = (np.array(inversion_matrix),)
    else:
        v = _get_model(layer, model)

    if gap_analysis:
        if dc_sensitivity:
            dpdx = dc_sensitivity
        else:
            dpdx = _get_dc_sensitivity(layer, model_dc)

    for _, row in df.iterrows():
        u0 = np.array([*lambda0_um, *fsr0_THz])
        arr = np.array(
            [
                row.ring_resonance_um,
                row.disk_resonance_um,
                row.ring_fsr_THz,
                row.disk_fsr_THz,
            ]
        )
        invert = np.matmul(v, arr / u0 - 1)[0]  # w, r, t, n

        if gap_analysis:
            coeffs = row.coeffs_cross_power_fraction_1p1um_pi4_dc if model_dc == '1p1um' else row.coeffs_cross_power_fraction_2um_pi4_dc
            xpwr = np.polyval(coeffs, 1.560)
            dg = (dpdx[3] ** (-1)) * (xpwr - xpwr0 - dpdx[0] * invert[0] - dpdx[1] * invert[2] - dpdx[2] * invert[3])
            opcm_params = np.append(invert, dg)
        else:
            opcm_params = np.array(invert)

        opcm_results.append(list(opcm_params))

    fom_titles = FOM_TITLES + ['g'] if gap_analysis else FOM_TITLES
    opcm_df = pd.DataFrame(opcm_results, columns=fom_titles)

    return opcm_df


def fsr_from_resonances_1560nm(resonances_m, error_threshold=None):
    """
       A wrapper function to change the default target_wl to 1560nm instead of 1560.61nm, following wavelength where the
        sensitivity matrices are calculated.
    """
    return fsr_from_resonances(resonances_m, target_wl_m=1560 * 1e-9, error_threshold=error_threshold)


def _calculate_fsr_THz(df):
    df["ring_fsr_THz"] = df["wavelength_m_ring"].apply(fsr_from_resonances_1560nm)
    df["disk_fsr_THz"] = df["wavelength_m_disk"].apply(fsr_from_resonances_1560nm)
    # Drop rows for which fsr cannnot be calculated
    df.dropna(inplace=True)


def _limit_fsr(
    df, ring_min_fsr_THz, ring_max_fsr_THz, disk_min_fsr_THz, disk_max_fsr_THz
):
    df = df.query("ring_fsr_THz >= @ring_min_fsr_THz") if ring_min_fsr_THz else df
    df = df.query("ring_fsr_THz <= @ring_max_fsr_THz") if ring_max_fsr_THz else df
    df = df.query("disk_fsr_THz >= @disk_min_fsr_THz") if disk_min_fsr_THz else df
    df = df.query("disk_fsr_THz <= @disk_max_fsr_THz") if disk_max_fsr_THz else df
    return df


def _pivot_to_opcm(df):
    values = [
        "measurement_id",
        "analysis_id",
        "wavelength_m",
        "fsr_m",
        "er_dB",
        "device_x",
        "device_y",
    ]
    index_excludes = values + ["device_type", "device_name"]
    df1 = df.pivot(
        index=[x for x in df.columns if x not in index_excludes],
        columns="device_type",
        values=values,
    )
    df1.columns = df1.columns.to_series().apply(lambda x: "_".join(x))
    df1.dropna(inplace=True)
    df1.reset_index(inplace=True)
    return df1


def _query_peak_finder_results(
    die_id: int,
    run_id: Optional[int],
    device_group_id: Optional[str],
    device_masks: Optional[List[str]],
) -> pd.DataFrame:
    # Get the wafer_id of the die so we can include all results from the wafer for the correlation
    wafer_id = models.Die.query.get(die_id).wafer_id

    df2 = _query_wafer_results(
        wafer_id,
        run_id=run_id,
        device_group_id=device_group_id,
        device_masks=device_masks,
    )

    return df2


def _query_standalone_splitter_2x2_results(
        die_id: int,
        run_id: Optional[int],
        device_group_id: Optional[str],
        device_masks: Optional[List[str]],
) -> pd.DataFrame:
    # Get the wafer_id of the die so we can include all results from the wafer for the correlation
    wafer_id = models.Die.query.get(die_id).wafer_id

    try:
        df2 = _query_wafer_results(
            wafer_id,
            run_id=run_id,
            analysis_function_name="standalone_splitter_2x2",
            device_group_id=device_group_id,
            device_masks=device_masks,
        )
    except _NoPeakFinderResultsError:
        # If no peak finder results, return empty dataframe
        return None

    return df2


def _query_wafer_results(
    wafer_id: int,
    run_id: Optional[int],
    device_group_id: Optional[str],
    device_masks: Optional[List[str]],
    analysis_function_name: str = "peak_finder",
):
    query = (
        models.Analysis.query.join(
            models.Measurement, models.Measurement.id == models.Analysis.measurement_id
        )
        .join(models.Die, models.Die.id == models.Measurement.die_id)
        .join(models.Wafer, models.Wafer.id == models.Die.wafer_id)
        .join(models.Run, models.Run.id == models.Measurement.run_id)
        .join(models.Device, models.Device.id == models.Measurement.device_id)
        .join(models.Cell, models.Cell.id == models.Device.cell_id)
        .join(
            models.device_device_group_association,
            models.device_device_group_association.c.device_id == models.Device.id,
        )
        .join(
            models.DeviceGroup,
            models.device_device_group_association.c.device_group_id
            == models.DeviceGroup.id,
        )
        .filter(models.Analysis.function_name == analysis_function_name)
        .filter(models.Analysis.is_bad == False)
        .filter(models.Analysis.is_latest == True)
        .filter(models.Measurement.is_bad == False)
        .filter(models.Die.wafer_id == wafer_id)
    )
    if analysis_function_name == "peak_finder":
        query = (
            query.with_entities(
                models.Measurement.teststation_id.label("teststation_id"),
                models.Run.id.label("run_id"),
                models.Wafer.id.label("wafer_id"),
                models.Wafer.name.label("wafer_name"),
                models.Die.id.label("die_id"),
                models.Die.x.label("die_x"),
                models.Die.y.label("die_y"),
                models.DeviceGroup.name.label("device_group_name"),
                models.Cell.name.label("device_name"),
                models.Device.x.label("device_x"),
                models.Device.y.label("device_y"),
                models.Measurement.id.label("measurement_id"),
                models.Analysis.id.label("analysis_id"),
                models.Analysis.output["wavelength_m"].label("wavelength_m"),
                models.Analysis.output["fsr_m"].label("fsr_m"),
                models.Analysis.output["er_dB"].label("er_dB"),
                models.Analysis.output["optical_in"].label("optical_in"),
                models.Analysis.output["optical_out"].label("optical_out"),
                models.Analysis.meta["spectrum_foms"].label("spectrum_foms"),
            )
        )
    elif analysis_function_name == "standalone_splitter_2x2":
        query = (
            query.with_entities(
                models.Measurement.teststation_id.label("teststation_id"),
                models.Run.id.label("run_id"),
                models.Wafer.id.label("wafer_id"),
                models.Wafer.name.label("wafer_name"),
                models.Die.id.label("die_id"),
                models.Die.x.label("die_x"),
                models.Die.y.label("die_y"),
                models.DeviceGroup.name.label("device_group_name"),
                models.Cell.name.label("device_name"),
                models.Device.x.label("device_x"),
                models.Device.y.label("device_y"),
                models.Measurement.id.label("measurement_id"),
                models.Analysis.id.label("analysis_id"),
                models.Analysis.output["coeffs_cross_power_fraction"].label("coeffs_cross_power_fraction"),
                models.Analysis.output["signal_cross_power_fraction"].label("signal_cross_power_fraction"),
            )
        )
    # Limit to a specific device group
    query = (
        query.filter(models.DeviceGroup.name == device_group_id)
        if device_group_id
        else query
    )

    # Limit to a specific run
    query = query.filter(models.Run.id == run_id) if run_id else query

    # Exclude devices with names that device_mask matches against, e.g. ["RING_SMALL"]
    # Note that AMZIs are always excluded, since we only consider ring and disk
    if not device_masks:
        device_masks = ["AMZI"]
    else:
        device_masks = list(set(device_masks) | {"AMZI"})
    if device_masks:
        for device_mask in device_masks:
            query = query.filter(~models.Cell.name.contains(device_mask))

    df = pd.DataFrame(query.all())

    if len(df) == 0:
        raise _NoPeakFinderResultsError

    values = [
        "measurement_id",
        "analysis_id",
        "device_x",
        "device_y",
        "wavelength_m",
        "fsr_m",
        "er_dB",
        "optical_in",
        "optical_out",
        "spectrum_foms",
        "coeffs_cross_power_fraction",
        "signal_cross_power_fraction"
    ]
    # HACK this can be simplified once we get unique non-bad analysis_id for a measurement

    df2 = (
        df.groupby([x for x in df.columns if x not in values])
        .agg({"analysis_id": "max"})
        .reset_index()
        .merge(df, on="analysis_id", how="left", suffixes=("", "_del"))
    )
    df2 = df2.drop(columns=df2.filter(regex="_del$").columns)

    return df2


def _query_wafer_size(die_id: int):
    # use project id to determine wafer size
    analysis_meta = (
        models.Wafer.query
        .join(models.Die)
        .join(models.Lot)
        .filter(models.Die.id == die_id)
        .with_entities(
            models.Lot.project_id,
            # models.Lot.wafer_size,
        )
    )
    project_id = int(analysis_meta.all()[0][0])
    projects_200mm = [33, 36, 38, 64, 65, 66, 67, 71, 72, 74, 76, 78, 79, 82, 90, 99, 109]
    projects_300mm = [23, 26, 31, 35, 75, 97, 98, 116, 118]
    if project_id in projects_200mm:
        return '200mm'
    elif project_id in projects_300mm:
        return '300mm'
    else:
        return '200mm'


def _select_io(df):
    df[["si", "so"]] = df.apply(_find_max_io, axis=1, result_type="expand")
    df = df.apply(_project_on_max_io, axis=1, result_type="expand")
    # Remove the nan in the beginning of the fsr_m list since it no longer needs to match in length
    # df["fsr_m"] = df["fsr_m"].apply(lambda l: l[1:])  # noqa
    df = df.drop(columns=["si", "so", "optical_in", "optical_out", "spectrum_foms"])
    return df


def _find_max_io(row):
    try:
        p = row["spectrum_foms"]["average_power_dBm"]
    except KeyError:
        p = row["spectrum_foms"]["optical_power_dBm"]
    i = p.index(max(p))
    optical_in = row["spectrum_foms"]["optical_in"][i]
    optical_out = row["spectrum_foms"]["optical_out"][i]
    return optical_in, optical_out


def _project_on_max_io(row):
    si, so = row[["si", "so"]]
    peaks = pd.DataFrame(
        {
            key: row[key]
            for key in ["wavelength_m", "fsr_m", "er_dB", "optical_in", "optical_out"]
        }
    )
    peaks = peaks.query("optical_in == @si and optical_out == @so")

    peaks = pd.Series(peaks.to_dict(orient="list"))
    return pd.concat([row.drop(peaks.index), peaks])


def _get_model(layer, model):
    models = {
        "WG350": {},
        "WY800": {},
    }
    models["WG350"]["GF"] = (
        np.array(
            [
                [
                    21768.42076610052,
                    -16870.92503480796,
                    14508.088065925183,
                    -14496.971680889119,
                ],
                [
                    8383.415512022217,
                    -531.4758829672551,
                    25863.014168740952,
                    -24997.38553191863,
                ],
                [
                    -700.4321065256289,
                    8327.388773582261,
                    -2160.847863184968,
                    7155.619444535712,
                ],
                [
                    -0.1795774353709949,
                    -4.246798309265799,
                    -0.5540001862885997,
                    -3.6492198677219116,
                ],
            ]
        ),
    )
    models["WG350"]["GF_v2"] = (
        np.array(
            [
                [
                    27026.3,
                    -19392.6,
                    16625.6,
                    -16474.6,
                ],
                [
                    19141.4,
                    -5896.5,
                    30824.2,
                    -29487.3,
                ],
                [
                    -2206.94,
                    10653.2,
                    -3553.93,
                    9050.17,
                ],
                [
                    0.181715,
                    -6.25949,
                    0.292623,
                    -5.31762,
                ],
            ]
        ),
    )
    models["WG350"]["LGT"] = (
        np.array(
            [
                [
                    29549.055762382875,
                    -20182.7004662647,
                    17871.624376424406,
                    -17404.14118289872,
                ],
                [
                    22257.685256290533,
                    -6725.892049962767,
                    32110.382881162775,
                    -30256.862314254442,
                ],
                [
                    -2715.4947653419836,
                    10722.367703705533,
                    -3917.5491800952736,
                    9246.215670800273,
                ],
                [
                    0.2351929203836036,
                    -5.954428222639065,
                    0.3393045879340845,
                    -5.134680050543867,
                ],
            ]
        ),
    )
    models["WG350"]["Default"] = (
        np.array(
            [
                [
                    27026.25459733293,
                    -19392.64833709729,
                    16625.6298380436,
                    -16474.60509442189,
                ],
                [
                    19141.378195109120,
                    -5896.503962920785,
                    30824.19154890439,
                    -29487.27472258032,
                ],
                [
                    -2206.938582521191,
                    10653.172732784620,
                    -3553.928923554868,
                    9050.17255634719,
                ],
                [
                    0.1817148876272922,
                    -6.259492517829132,
                    0.2926233652779756,
                    -5.317616528189930,
                ],
            ]
        ),
    )
    models["WG350"]["LGT_PSD"] = (
        np.array(
            [
                [
                    31863.8182184680400,
                    -24179.0166988046200,
                    20474.4904921824300,
                    -20426.4428143907100,
                ],
                [
                    16802.0175761579300,
                    -8684.7031224916800,
                    22376.2463930510100,
                    -21861.0846485531600,
                ],
                [
                    -4390.5420054627520,
                    13514.3744997315400,
                    -5847.1459911268610,
                    11416.9488912538800,
                ],
                [
                    1.20975810826268000000,
                    -7.92193958704424800000,
                    1.61110684379292300000,
                    -6.69245767805840100000,
                ],
            ]
        ),
    )
    models["WG350"]["LGT_ThinTOX"] = (
        np.array(
            [
                [
                    29452.9947275089700,
                    -28563.7280718000400,
                    18243.8906820756200,
                    -24300.0080243930700,
                ],
                [
                    22662.9251666820600,
                    -19526.1756722315600,
                    33246.7958021793800,
                    -41197.9392740723000,
                ],
                [
                    -2248.6019630642010,
                    2003.3189291280890,
                    -3298.7273159372180,
                    1704.2826458389300,
                ],
                [
                    -693.0454578867642,
                    13370.2313577534600,
                    -1016.7063894233610,
                    11374.4511383358200,
                ],
            ]
        ),
    )
    models["WY800"]["GF"] = (
        np.array(
            [
                [
                    11382.712990449461,
                    -10710.97765172392,
                    9173.444023329703,
                    -9694.429295546139,
                ],
                [
                    -3885.173101644131,
                    4658.189785109882,
                    15184.069205393835,
                    -15454.162194106977,
                ],
                [
                    84.54877670613278,
                    11168.098692627227,
                    -330.4343057941341,
                    10108.166281528016,
                ],
                [
                    0.36662421505428255,
                    -0.5393050901113448,
                    -1.432844125110351,
                    -0.48812118135368054,
                ],
            ]
        ),
    )
    models["WY800"]["LGT"] = (
        np.array(
            [
                [
                    11049.986411336828,
                    -9519.568866,
                    18092.372157289177,
                    -18821.1069,
                ],
                [
                    -126296.1255,
                    183564.01920343962,
                    772326.7841022739,
                    -786334.5771,
                ],
                [
                    1500.127981598741,
                    9916.680072319949,
                    -9173.591152,
                    19606.234104521125,
                ],
                [
                    0.17344060357803098,
                    -0.479254705,
                    -1.060624964,
                    -0.94753283,
                ],
            ]
        )
    )

    return models[layer][model]


def _get_dc_sensitivity(layer, model):
    # return cross power fraction sensitivity
    # [dP/dw, dP/dt, dP/dn, dP/dg]
    sensitivity = {
        "WG350": {},
        "WY800": {},
    }
    sensitivity["WG350"]["1p1um"] = (
        np.array(
            [
                -4.830444006609369e-05-0.00229159630336222,  # dw
                -0.003074464480658512,                       # dt
                -3.6905793590377156,                         # dn
                -0.00229159630336222,                        # dg
            ]
        )
    )
    sensitivity["WG350"]["2um"] = (
        np.array(
            [
                0.0019662996033085857-0.0028750288953694027,
                -0.002368678660863088,
                -3.066777816556232,
                -0.0028750288953694027,
            ]
        )
    )

    return sensitivity[layer][model]


def _add_device_type(df):
    df["device_type"] = (
        df["device_name"]
        # Separate out AMZI_LONG and AMZI_SHORT before catchall AMZI. Since we ignore
        # AMZIs in this analysis, this makes pivoting on device_type more robust
        # without needing to always configure device_masks=["AMZI"]
        # .* is used to match characters at the end
        .str.extract(r"(?i).*(RING|DISK|AMZI_LONG|AMZI_SHORT|AMZI|1P1UM_PI4_DC|2UM_PI4_DC).*", expand=False)
        .dropna()
        .str.lower()
    )
    return df


def _drop_abnormal_devices(df, ring_resonance_counts, disk_resonance_counts):
    # Drop devices with abnormal number of resonances
    if ring_resonance_counts:
        df = df[df["wavelength_m_ring"].apply(len).between(*ring_resonance_counts)]
    if disk_resonance_counts:
        df = df[df["wavelength_m_disk"].apply(len).between(*disk_resonance_counts)]


def _limit_wavelengths(df, min_wavelength_m, max_wavelength_m):
    if not min_wavelength_m and not max_wavelength_m:
        return df
    # Don't use iterrows since we're mutating the df beneath the row iterator
    for i in df.index:
        if min_wavelength_m:
            pre_min = len(df.at[i, "wavelength_m"])
            ws = [w for w in df.at[i, "wavelength_m"] if w >= min_wavelength_m]
            post_min = len(ws)
            diff_min = pre_min - post_min
            if diff_min > 0:
                df.at[i, "wavelength_m"] = ws
                df.at[i, "fsr_m"] = df.at[i, "fsr_m"][diff_min:]
                df.at[i, "er_dB"] = df.at[i, "er_dB"][diff_min:]
        if max_wavelength_m:
            pre_max = len(df.at[i, "wavelength_m"])
            ws = [w for w in df.at[i, "wavelength_m"] if w <= max_wavelength_m]
            post_max = len(ws)
            diff_max = pre_max - post_max
            if diff_max > 0:
                df.at[i, "wavelength_m"] = ws
                l = len(df.at[i, "fsr_m"])
                df.at[i, "fsr_m"] = df.at[i, "fsr_m"][: l - diff_max]
                l = len(df.at[i, "er_dB"])
                df.at[i, "er_dB"] = df.at[i, "er_dB"][: l - diff_max]
    df = df[df["wavelength_m"].apply(len) >= 2]
    return df


def _limit_er(df, min_er_ring_dB, min_er_disk_dB):
    if not min_er_ring_dB and not min_er_disk_dB:
        return df
    # Don't use iterrows since we're mutating the df beneath the row iterator
    for i in df.index:
        if min_er_ring_dB:
            er_mask = np.array(df.at[i, "er_dB_ring"]) >= min_er_ring_dB
            df.at[i, "wavelength_m_ring"] = np.array(df.at[i, "wavelength_m_ring"])[
                er_mask
            ].tolist()
            df.at[i, "fsr_m_ring"] = np.array(df.at[i, "fsr_m_ring"])[
                er_mask[:-1]
            ].tolist()
            df.at[i, "er_dB_ring"] = np.array(df.at[i, "er_dB_ring"])[er_mask].tolist()
        if min_er_disk_dB:
            er_mask = np.array(df.at[i, "er_dB_disk"]) >= min_er_disk_dB
            df.at[i, "wavelength_m_disk"] = np.array(df.at[i, "wavelength_m_disk"])[
                er_mask
            ].tolist()
            df.at[i, "fsr_m_disk"] = np.array(df.at[i, "fsr_m_disk"])[
                er_mask[:-1]
            ].tolist()
            df.at[i, "er_dB_disk"] = np.array(df.at[i, "er_dB_disk"])[er_mask].tolist()
    df = df[df["wavelength_m_ring"].apply(len) >= 2]
    df = df[df["wavelength_m_disk"].apply(len) >= 2]
    return df


def _dbscan_supp_plot(X, db, labels, n_clusters_, n_noise_, cluster_i, title_prefix=""):
    unique_labels = set(labels)
    core_samples_mask = np.zeros_like(labels, dtype=bool)
    core_samples_mask[db.core_sample_indices_] = True
    colors = [cc.cm.glasbey_hv(each) for each in np.linspace(0, 1, len(unique_labels))]
    fig = plt.figure(figsize=(6.4, 4.8))
    for k, col in zip(unique_labels, colors):
        ec = None
        # Chosen resonance mode
        if k == cluster_i:
            size = 140
            marker = "D"
        # All other modes
        else:
            size = 60
            marker = "o"
        # Ungrouped noise points
        if k == -1:
            col = [1, 1, 1, 1]
            size = 30
            ec = "k"
        class_member_mask = labels == k

        xy = X[class_member_mask & core_samples_mask]
        plt.scatter(
            xy[:, 0], xy[:, 1], marker=marker, color=tuple(col), edgecolors="k", s=size
        )

        xy = X[class_member_mask & ~core_samples_mask]
        plt.scatter(
            xy[:, 0], xy[:, 1], marker=marker, color=tuple(col), edgecolors=ec, s=size
        )

    plt.title(f"{title_prefix} DBSCAN - Clusters: {n_clusters_}, Noise: {n_noise_}")
    plt.xlabel("FSR (THz)")
    plt.ylabel("Resonance (um)")
    plt.close()
    return fig


def _summary_plot(
    X_ring,
    labels_ring,
    cluster_i_ring,
    X_disk,
    labels_disk,
    cluster_i_disk,
    df,
    die_row,
    ring_mask,
    disk_mask,
    device_group_id,
):
    blu, red, gld = cc.glasbey_hv[:3]
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 4.8))
    X_s = (X_ring, X_disk)
    labels_s = (labels_ring, labels_disk)
    cluster_i_s = (cluster_i_ring, cluster_i_disk)
    mask_s = (ring_mask, disk_mask)
    device_s = ("Ring", "Disk")
    for col, X, labels, cluster_i, mask, device in zip(
        axes, X_s, labels_s, cluster_i_s, mask_s, device_s
    ):
        unique_labels = set(labels)
        for k in unique_labels:
            class_member_mask = labels == k
            xy = X[class_member_mask]
            # Plot all chosen resonances
            if k == cluster_i:
                color = (*blu, 0.6)
                col.scatter(xy[:, 0], xy[:, 1], color=color, s=80)
            # Plot all other resonances
            else:
                color = (*gld, 0.4)
                col.scatter(xy[:, 0], xy[:, 1], color=color)
        # Plot the specific point for this die
        die_fsr = X[labels == cluster_i][:, 0][mask[labels == cluster_i]]
        die_res = X[labels == cluster_i][:, 1][mask[labels == cluster_i]]
        col.scatter(die_fsr, die_res, color=red, s=100, marker="D", edgecolors="k")
        if device == "Disk":
            col.set_yticklabels([])
    fig.supxlabel("FSR (THz)")
    fig.supylabel("Resonance (um)")
    wafer_name = df.iloc[die_row].wafer_name
    run_id = df.iloc[die_row].run_id
    die_x = df.iloc[die_row].die_x
    die_y = df.iloc[die_row].die_y
    device_group_id = device_group_id or "OPCM correlation"
    fig.suptitle(
        f"{device_group_id} - {wafer_name} - ({die_x}, {die_y}) - Run {run_id}",
    )

    plt.close()
    return fig


def _std_summary_plot(
    df,
    ring_curve,
    disk_curve,
    device_group_id,
    wafer_name,
    run_id,
):
    blu, red, gld = cc.glasbey_hv[:3]
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 4.8))
    ring_chosen_resonances_fsrs = []
    ring_resonances_fsrs = []
    disk_chosen_resonances_fsrs = []
    disk_resonances_fsrs = []
    for _, row in df.iterrows():
        ring_chosen_resonances_fsrs.append([row.ring_fsr_THz, row.ring_resonance_um])
        for res in row.wavelength_m_ring:
            res_um = res * 1e6
            ring_resonances_fsrs.append([row.ring_fsr_THz, res_um])
        disk_chosen_resonances_fsrs.append([row.disk_fsr_THz, row.disk_resonance_um])
        for res in row.wavelength_m_disk:
            res_um = res * 1e6
            disk_resonances_fsrs.append([row.disk_fsr_THz, res_um])
    ring_xs = np.array(ring_resonances_fsrs).T[0]
    ring_fsr_curve = np.linspace(np.min(ring_xs), np.max(ring_xs), 100)
    ring_res_curve = ring_curve(ring_fsr_curve)
    disk_xs = np.array(disk_resonances_fsrs).T[0]
    disk_fsr_curve = np.linspace(np.min(disk_xs), np.max(disk_xs), 100)
    disk_res_curve = disk_curve(disk_fsr_curve)
    axes[0].scatter(*np.array(ring_resonances_fsrs).T, color=(*gld, 0.4))
    axes[0].scatter(*np.array(ring_chosen_resonances_fsrs).T, color=(*blu, 0.6))
    axes[0].plot(ring_fsr_curve, ring_res_curve, linestyle="-", color=red)
    axes[1].scatter(*np.array(disk_resonances_fsrs).T, color=(*gld, 0.4))
    axes[1].scatter(*np.array(disk_chosen_resonances_fsrs).T, color=(*blu, 0.6))
    axes[1].plot(disk_fsr_curve, disk_res_curve, linestyle="-", color=red)
    axes[1].set_yticklabels([])
    fig.supxlabel("FSR (THz)")
    fig.supylabel("Resonance (um)")
    fig.suptitle(
        f"{device_group_id} - {wafer_name} - Run {run_id}",
    )
    plt.close()
    return fig


def _poly_summary_plot(
    df,
    ring_correlation,
    disk_correlation,
    device_group_id,
    wafer_name,
    run_id,
):
    blu, red, gld = cc.glasbey_hv[:3]
    fig, axes = plt.subplots(2, 1, figsize=(6.4, 4.8))
    ring_chosen_resonances_fsrs = []
    ring_resonances_fsrs = []
    disk_chosen_resonances_fsrs = []
    disk_resonances_fsrs = []
    for _, row in df.iterrows():
        ring_chosen_resonances_fsrs.append([row.ring_resonance_um, row.ring_fsr_THz])
        for res in row.wavelength_m_ring:
            res_um = res * 1e6
            ring_resonances_fsrs.append([res_um, row.ring_fsr_THz])
        disk_chosen_resonances_fsrs.append([row.disk_resonance_um, row.disk_fsr_THz])
        for res in row.wavelength_m_disk:
            res_um = res * 1e6
            disk_resonances_fsrs.append([res_um, row.disk_fsr_THz])
    ring_res_curve = np.linspace(1.5, 1.6, 100)
    ring_fsr_curve = ring_correlation(ring_res_curve)
    disk_res_curve = np.linspace(1.5, 1.6, 100)
    disk_fsr_curve = disk_correlation(disk_res_curve)

    axes[0].scatter(*np.array(ring_resonances_fsrs).T, color=(*gld, 0.4))
    axes[0].scatter(*np.array(ring_chosen_resonances_fsrs).T, color=(*blu, 0.6))
    axes[0].plot(ring_res_curve, ring_fsr_curve, linestyle="-", color=red)
    axes[0].set_ylim(0.79, 0.83)
    axes[0].set_xlim(1.5, 1.6)
    axes[0].grid()
    axes[0].annotate('Ring', xy=(1.52, 0.795), fontsize=12)
    axes[1].scatter(*np.array(disk_resonances_fsrs).T, color=(*gld, 0.4))
    axes[1].scatter(*np.array(disk_chosen_resonances_fsrs).T, color=(*blu, 0.6))
    axes[1].plot(disk_res_curve, disk_fsr_curve, linestyle="-", color=red)
    axes[1].set_ylim(0.99, 1.03)
    axes[1].set_xlim(1.5, 1.6)
    axes[1].grid()
    axes[1].annotate('Disk', xy=(1.52, 0.995), fontsize=12)
    fig.supylabel("FSR (THz)")
    fig.supxlabel("Resonance (um)")
    fig.suptitle(
        f"{device_group_id} - {wafer_name} - Run {run_id}",
    )
    # plt.savefig('summary.png')
    plt.close()
    return fig


def _sorted_summary_plot(
    ring_df,
    disk_df,
    ring_mode,
    disk_mode,
    ring_idx,
    disk_idx,
    device_group_id,
    wafer_name,
    run_id,
    ring_target,
    disk_target,
):
    blu, red, gld = cc.glasbey_hv[:3]
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 4.8))
    axes[0].scatter(*ring_df.values[ring_mode != ring_idx].T[::-1], color=(*gld, 0.4))
    axes[0].scatter(*ring_df.values[ring_mode == ring_idx].T[::-1], color=(*blu, 0.6))
    axes[0].scatter(
        *ring_target[::-1], color=red, marker="X", edgecolor="k", linewidth=1, s=50
    )
    axes[1].scatter(*disk_df.values[disk_mode != disk_idx].T[::-1], color=(*gld, 0.4))
    axes[1].scatter(*disk_df.values[disk_mode == disk_idx].T[::-1], color=(*blu, 0.6))
    axes[1].scatter(
        *disk_target[::-1], color=red, marker="X", edgecolor="k", linewidth=1, s=50
    )
    ymin, ymax = axes[0].get_ylim()
    axes[1].set_ylim(ymin, ymax)
    axes[1].set_yticklabels([])
    fig.supxlabel("FSR (THz)")
    fig.supylabel("Resonance (THz)")
    fig.suptitle(
        f"{device_group_id} - {wafer_name} - Run {run_id}",
    )
    plt.close()
    return fig


def _sorted_resonances_plot(
    X_freq_ring,
    X_fsr_ring,
    X_freq_ring_sorted,
    X_fsr_ring_sorted,
    mode_eps,
    mode_min_samples,
    mode_stdev_threshold,
    osc_type="Ring",
):
    fig, axes = plt.subplots(1, 2, figsize=(6.4, 4.8))
    plt.rcParams["axes.prop_cycle"] = plt.cycler(color=cc.glasbey_hv)
    axes[0].plot(X_freq_ring, X_fsr_ring, ".", markersize=12)
    axes[0].set_title("Unsorted")
    axes[1].plot(X_freq_ring_sorted, X_fsr_ring_sorted, ".", markersize=12)
    axes[1].set_title("Sorted")
    fig.supxlabel("Resonance (THz)")
    fig.supylabel("FSR (THz)")
    fig.suptitle(
        f"{osc_type} resonance sorting\nThresholds: $\\epsilon$ = {mode_eps}, "
        f"minPts = {mode_min_samples}, "
        f"$\\sigma_\\text{{scaled}}$ = {mode_stdev_threshold}"
    )
    plt.close()
    return fig


def _plot_cluster_histogram(X, labels, cluster_props, stdev_threshold, osc_type):
    _, cy = X.T
    colors = cc.glasbey_hv[: len(set(labels))]
    cs = [cy[labels == k] for k in set(labels)]
    xx = np.linspace(cy.min(), cy.max(), 500)
    ws = {
        k: np.where(
            np.abs(xx - cluster_props[k]["y_mean"]) < cluster_props[k]["y_stdev"], 1, 0
        )
        for k in cluster_props
        if k != -1
    }
    fig, ax = plt.subplots()
    for k in ws.keys():
        plt.axvline(
            cluster_props[k]["y_mean"], color="k", linestyle="dashed", linewidth=1
        )
        plt.fill_between(
            xx,
            0,
            1,
            where=ws[k],
            color=colors[k],
            alpha=0.2,
            transform=ax.get_xaxis_transform(),
        )
        plt.axvline(
            cluster_props[k]["y_mean"] + stdev_threshold,
            color=colors[k],
            linestyle="dashed",
            linewidth=1,
        )
        plt.axvline(
            cluster_props[k]["y_mean"] - stdev_threshold,
            color=colors[k],
            linestyle="dashed",
            linewidth=1,
        )
    plt.hist(cs, bins=30, color=colors, stacked=True)
    plt.title(
        f"{osc_type} cluster histogram $\\sigma_{{\\text{{th}}}} = {stdev_threshold}$"
    )
    plt.close()
    return fig


def _plot_sorted_r2(x, y, r2, r2_threshold, osc_type="Ring"):
    fig, ax = plt.subplots()
    plt.plot(x, y, ".")
    plt.title(f"{osc_type} projected sorted modes\n$R^2 = {r2:.3f} > {r2_threshold}$")
    plt.close()
    return fig


if __name__ == "__main__":
    result = opcm_poly(
        die_id=151365,
        run_id=62910,
        device_group_id="OPCM_WG350_COPY_0",
    )

    print(result.output)
