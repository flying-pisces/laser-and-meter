# author: Marco Eppenberger
# date: 11/04/24
# (c) PsiQuantum, 2024


#
# Optical Packaging Data Analysis
#

from typing import Optional

from matplotlib import pyplot as plt
import numpy as np
import pandas as pd
import pytz

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.run.optpkg_f2c_attach_extraction import (
    average_range_of_spectrum, find_keys_in_dicts, retrieve_sorted_optical_path_objects
)
from maskhub.analysis_functions.utils.constants import SIGNAL_WAVELENGTH_NM
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png


def optpkg_PCL_extraction(
    run_id: int,
    target_wavelength_analysis_nm: Optional[float] = SIGNAL_WAVELENGTH_NM,  # [nm]
    averaging_bandwidth_nm: Optional[float] = 0.2,  # [nm]
) -> AnalysisFunctionOutput:
    """
    Extracts optical loss values for measurements taken with the precision cutback loss method.

    Args:
        run_id (int): run ID which includes all measurements from one run of PCl measurements
        target_wavelength_analysis_nm (float or None): wavelength at which the optical loss should be extracted, set to
          None to take the default signal-photon wavelength.
        averaging_bandwidth_nm (float or None): span around the target wavelength over which the spectra should be
          averaged to extract the loss number, set to None to take nearest value

    Raises:
        ValueError: if given analysis parameters are out of allowed range

    Returns:
        The extracted insertion loss numbers at the target wavelength.

        The :code:`meta` fields are specified as follows: ::

            {
                'warnings': List[str],                  # warnings from algorithm execution, observe these carefully!
                'run_id': int,                          # id of the run analysed
                'station_id': int,                      # MaskHub ID of the station at which the process was executed
                'station_name': str,                    # human readable name of the station
                'target_wavelength_analysis_nm': float, # wavelength at which transmission data was extracted
                'averaging_bandwidth_nm': float,        # span over which transmission data was averaged
                'measurement_ids': List[int],           # list of measurement IDs evaluated
            }

        The :code:`output` field is a dict-of-lists representing a dataframe/table with the exctracted insertion loss
        numbers for all optical paths at the different cryo cycling stages ::

            {
                'measurement_id': int,                  # MaskHub ID of the measurement of this row
                'timestamp': str,                       # timestamp of when measurement was taken
                'operator_name': str,                   # name of the operator executing measurements
                'jira_ticket': str,                     # jira ticket of measurement request, e.g. BV-116
                'subassembly_number': str,              # serial number of the subassembly ("BR-xxx" or "SA-xxx")
                'subassembly_mhid': int,                # MaskHub ID of the subassembly
                'SAR_number': str,                      # subassembly request number
                'SAR_mhid': int,                        # MaskHub ID of subassembly request
                'SAR_description': str,                 # human readable description of the SAR
                'SAD_number': str,                      # subassembly definition number
                'SAD_mhid': int,                        # MaskHub ID of subassembly definition
                'SAD_description': str,                 # human readable description of the SAD
                'cryo_status': str,                     # measurement designator for cryo-cycling
                'opt_path_id': int,                     # MaskHub ID of the optical path of this row
                'opt_path_name': str,                   # human readable name of the optical path
                'fau_cFAU_fiber_id': int,               # MaskHub ID of the fiber in cFAU
                'fau_cFAU_fiber_index': int,            # FAU channel
                'fau_cFAU_fiber_identifier': str,       # A unique name for each fiber in the subassembly
                'fau_cFAU_name': str,                   # The name of the FAU the fiber belongs to
                'sample_ec_port_id': int,               # MaskHub ID of the subdie port / edge coupler
                'sample_ec_port_group_name': str,       # port group name of the involved port
                'sample_ec_index': int,                 # edge coupler index in said port group
                'spectra_samples_averaged': int,        # how many spectrum samples were averaged
                'single_facet_transmission_dB': float,  # calibrated DUT loss at target WL
                'median_of_sf_transmissions_dB': float, # median of all calibrated DUT loss values
            }

    """

    # return values
    global_outputs = {}
    global_meta = {"warnings": []}

    #
    # parameter checks
    #
    if (target_wavelength_analysis_nm is not None) and (target_wavelength_analysis_nm < 0.0):
        raise ValueError("Parameter target_wavelength_analysis_nm must be non-negative float or None!")

    if (averaging_bandwidth_nm is not None) and (averaging_bandwidth_nm < 0.0):
        raise ValueError("Parameter averaging_bandwidth_nm must be non-negative float or None!")

    #
    # global meta-data gathering
    #

    # run info
    run = models.db.session.get(models.Run, run_id)
    if run is None:
        raise ValueError(f"Run #{run_id} does not exist. Cannot continue.")
    global_meta["run_id"] = run_id

    # pre-filter measurements
    relevant_spectra_measurements = []
    for measurement in run.measurements:

        if measurement.is_bad:
            global_meta["warnings"].append(f"Ignoring measurement #{measurement.id} as it is flagged as bad.")
            continue

        # we need scans of type spectrum - we acquire these during optical building
        if measurement.type != "Precision Cutback Loss":
            global_meta["warnings"].append(f"Ignoring measurement #{measurement.id} for loss evaluation "
                                           "as its not of type Precision Cutback Loss.")
            continue

        # access optical path
        if measurement.optical_path_id is None:
            global_meta["warnings"].append(
                f"Measurement #{measurement.id}: does not have an optical path associated. Ignoring "
                "measurement for loss evaluation."
            )
            continue

        relevant_spectra_measurements.append(measurement)

    if not relevant_spectra_measurements:
        raise ValueError(
            f"Did not find any good measurements of type Precision Cutback Loss in run #{run_id}."
        )

    # setup/station
    unique_station_ids = set([m.teststation.id for m in relevant_spectra_measurements])
    if len(unique_station_ids) != 1:
        raise ValueError(f"Not all measurements in run #{run.id} are from same teststation. Cannot continue.")
    global_meta["station_id"] = relevant_spectra_measurements[0].teststation.id
    global_meta["station_name"] = relevant_spectra_measurements[0].teststation.name

    # determine f2c or c2c and error checking
    for m in relevant_spectra_measurements:
        m.sorted_op_segments, _, _, _ = retrieve_sorted_optical_path_objects(m.optical_path_id)

        if (m.optical_path.meta is not None) and ('f2c_analysis_sample_segments_indices' in m.optical_path.meta):
            sample_in_port_idx, sample_out_port_idx = m.optical_path.meta['f2c_analysis_sample_segments_indices']

            p1, p2 = m.sorted_op_segments[sample_in_port_idx], m.sorted_op_segments[sample_out_port_idx]
            if (p1.type is not models.Port) or (p2.type is not models.Port):
                raise ValueError(f"Optical path #{m.optical_path_id} has sample segments indicated in metadata key "
                                 "'f2c_analysis_sample_segments_indices' but segments at these indices are "
                                 "not all Ports.")
            m.sample_opseg_1, m.sample_opseg_2 = p1, p2

        elif len(m.sorted_op_segments) == 4:
            # if the metadata key "f2c_analysis_sample_segments_indices" is not present, we assume f2c if there
            # are four elements in the optical path (legacy data)
            m.fau_opseg_1, m.sample_opseg_1, m.sample_opseg_2, m.fau_opseg_2 = m.sorted_op_segments

        elif len(m.sorted_op_segments) == 2:
            # if the metadata key "f2c_analysis_sample_segments_indices" is not present, we assume f2f if there
            # are two elements in the optical path
            m.fau_opseg_1, m.fau_opseg_2 = m.sorted_op_segments
            m.sample_opseg_1 = None
            m.sample_opseg_2 = None

        else:
            raise ValueError(f"Cannot identify attach type from optical path #{m.optical_path_id} assoc. with "
                             f"measurement #{m.id}. Cannot continue.")

        f1, f2 = m.sorted_op_segments[0], m.sorted_op_segments[-1]
        if (f1.type is not models.Fiber) or (f2.type is not models.Fiber):
            raise ValueError(f"Optical path #{m.optical_path_id} does not have fiber as first and last segment."
                             " Cannot analyze PCL data.")
        m.fau_opseg_1, m.fau_opseg_2 = f1, f2

    # optical props
    if target_wavelength_analysis_nm is None:
        target_wavelength_analysis_nm = SIGNAL_WAVELENGTH_NM
    global_meta["target_wavelength_analysis_nm"] = target_wavelength_analysis_nm
    global_meta["averaging_bandwidth_nm"] = averaging_bandwidth_nm

    #
    # per-facet data evaluation
    #

    # analyse associated measurements
    il_meas_data = []
    raw_dfs = {}
    for measurement in relevant_spectra_measurements:

        # retrieve cryo cycling step
        try:
            this_cryo_status = measurement.test_meta['test_conditions']['TestMethod']['cryo_status']
        except KeyError as e:
            global_meta["warnings"].append(
                f"Cannot determine cryo status for measurement #{measurement.id}: {str(e)} Ignoring measurement."
            )
            continue

        # get timestamp
        try:
            this_timestamp_str = measurement.test_meta['test_run']['end_time_UTC']
            this_timestamp = pd.to_datetime(this_timestamp_str, utc=True, format='%Y%m%d_%H%M%S%f') \
                               .astimezone(pytz.timezone('US/Pacific'))
        except (KeyError, ValueError) as e:
            global_meta["warnings"].append(
                f"Cannot determine time stamp measurement #{measurement.id}: {str(e)}. Setting None."
            )
            this_timestamp = None

        # get operator
        this_operator_set = set(find_keys_in_dicts([measurement.test_meta], ('test_conditions', 'TestMethod', 'operator_name')))
        if this_operator_set:
            this_operator = this_operator_set.pop()
        else:
            this_operator = None

        # get Jira ticket
        this_jira_ticket_set = set(find_keys_in_dicts([measurement.test_meta], ('test_conditions', 'TestMethod', 'JIRA_ticket_number')))
        if this_jira_ticket_set:
            this_jira_ticket = this_jira_ticket_set.pop()
        else:
            this_jira_ticket = None

        # load data
        df = measurement_to_dataframe(measurement)
        raw_dfs[measurement.id] = df

        # read TE and TM powers
        pol_data = []
        for _, subdf in df.groupby('polarization'):

            # updated wavelength column name
            if 'wavelength_nm' in subdf.columns:
                wavelengths_nm = subdf['wavelength_nm'].to_numpy()
            # old wavelength column name
            else:
                wavelengths_nm = subdf['dut_wavelength_nm'].to_numpy()

            insertion_loss_dB = subdf['insertion_loss_dB'].to_numpy()

            sort_idxs = np.argsort(wavelengths_nm)
            wavelengths_nm = wavelengths_nm[sort_idxs]
            insertion_loss_dB = insertion_loss_dB[sort_idxs]

            this_il_dB, n_avg = average_range_of_spectrum(
                wavelengths_nm=wavelengths_nm,
                loss_dB=insertion_loss_dB,
                extraction_point_nm=target_wavelength_analysis_nm,
                averaging_bandwidth_nm=averaging_bandwidth_nm,
            )

            pol_data.append(this_il_dB)

        # get best and pdl
        if len(pol_data) != 2:
            global_meta["warnings"].append(
                f"Measurement #{measurement.id} has more than two polarization options Cannot measure PDL. "
                "Ignoring Measurement"
            )
            continue

        if (measurement.sample_opseg_1 is not None) and (measurement.sample_opseg_2 is not None):

            il_dB = np.min(pol_data)
            single_facet_pdl_dB = (np.max(pol_data) - il_dB) / 2.0  # single facet is half of fiber-to-fiber
            single_facet_transmission = -il_dB / 2.0  # single facet is half of fiber-to-fiber

            for sample_named_seg, fau_named_seg in zip(
                [measurement.sample_opseg_1, measurement.sample_opseg_2], [measurement.fau_opseg_1, measurement.fau_opseg_2]
            ):
                sample_seg = sample_named_seg.segment
                fau_seg = fau_named_seg.segment

                try:
                    sample_ec_index = int(sample_seg.name.split(".")[-1])
                except ValueError:
                    global_meta["warnings"].append(
                        f"Cannot deduce ec index from port {str(sample_seg.name)} (#{str(sample_seg.id)}) "
                        f"in optical path #{str(measurement.optical_path.id)}."
                    )
                    sample_ec_index = None

                this_row = {
                            "measurement_id": measurement.id,
                            "timestamp": this_timestamp,
                            "operator_name": this_operator,
                            "jira_ticket": this_jira_ticket,
                            "subassembly_number": str(measurement.subassembly.name).strip(),
                            "subassembly_mhid": measurement.subassembly.id,
                            "SAR_number": str(measurement.subassembly.subassembly_request.name).strip(),
                            "SAR_mhid": measurement.subassembly.subassembly_request.id,
                            "SAR_description": str(measurement.subassembly.subassembly_request.description).strip(),
                            "SAD_number": str(measurement.subassembly.subassembly_request.subassembly_definition.name).strip(),
                            "SAD_mhid": measurement.subassembly.subassembly_request.subassembly_definition.id,
                            "SAD_description": str(measurement.subassembly.subassembly_request.subassembly_definition.description).strip(),
                            "cryo_status": this_cryo_status,
                            "opt_path_id": measurement.optical_path.id,
                            "opt_path_name": measurement.optical_path.name,
                            "fau_cFAU_fiber_id": fau_seg.id,
                            "fau_cFAU_fiber_index": fau_seg.channel,
                            "fau_cFAU_fiber_identifier": fau_named_seg.name + str(fau_seg.channel),
                            "fau_cFAU_name": fau_named_seg.name,
                            "sample_ec_port_id": sample_seg.id,
                            "sample_ec_port_group_name": sample_seg.port_group_name,
                            "sample_ec_index": sample_ec_index,
                            "spectra_samples_averaged": n_avg,
                            "single_facet_transmission_dB": single_facet_transmission,
                            "single_facet_pdl_dB": single_facet_pdl_dB
                }

                il_meas_data.append(this_row)

        else:

            # we have less than 4 elements in the optical path, report whole optical path loss
            il_dB = np.min(pol_data)
            single_facet_pdl_dB = (np.max(pol_data) - il_dB)  # note, no /2!
            single_facet_transmission = -il_dB  # note, no /2!

            this_row = {
                        "measurement_id": measurement.id,
                        "timestamp": this_timestamp,
                        "operator_name": this_operator,
                        "jira_ticket": this_jira_ticket,
                        "subassembly_number": str(measurement.subassembly.name).strip(),
                        "subassembly_mhid": measurement.subassembly.id,
                        "SAR_number": str(measurement.subassembly.subassembly_request.name).strip(),
                        "SAR_mhid": measurement.subassembly.subassembly_request.id,
                        "SAR_description": str(measurement.subassembly.subassembly_request.description).strip(),
                        "SAD_number": str(measurement.subassembly.subassembly_request.subassembly_definition.name).strip(),
                        "SAD_mhid": measurement.subassembly.subassembly_request.subassembly_definition.id,
                        "SAD_description": str(measurement.subassembly.subassembly_request.subassembly_definition.description).strip(),
                        "cryo_status": this_cryo_status,
                        "opt_path_id": measurement.optical_path.id,
                        "opt_path_name": measurement.optical_path.name,
                        "fau_cFAU_fiber_id": measurement.fau_opseg_1.segment.id,
                        "fau_cFAU_fiber_index": measurement.fau_opseg_1.segment.channel,
                        "fau_cFAU_fiber_identifier": measurement.fau_opseg_1.name + str(measurement.fau_opseg_1.segment.channel),
                        "fau_cFAU_name": measurement.fau_opseg_1.name,
                        "sample_ec_port_id": None,
                        "sample_ec_port_group_name": None,
                        "sample_ec_index": None,
                        "spectra_samples_averaged": n_avg,
                        "single_facet_transmission_dB": single_facet_transmission,
                        "single_facet_pdl_dB": single_facet_pdl_dB
            }

            il_meas_data.append(this_row)

    if not il_meas_data:
        raise ValueError(f"No measurements in run #{run_id} elgible for PCL data extraction. Cannot continue.")

    output_df = pd.DataFrame(il_meas_data)

    # post processing
    output_df.sort_values(by=["timestamp", "sample_ec_index"], inplace=True)
    output_df["timestamp"] = output_df["timestamp"].astype(str)  # make it JSON serializable
    output_df["median_of_sf_transmissions_dB"] = output_df["single_facet_transmission_dB"].median()

    # save results to outputs
    global_outputs.update(output_df.replace(np.nan, None).to_dict(orient="list"))
    global_meta["measurement_ids"] = output_df["measurement_id"].unique().tolist()

    #
    # output plot generation
    #

    plot_df = output_df.copy()
    plot_df['br_at_cryo'] = plot_df["subassembly_number"].astype(str) + " at " + plot_df["cryo_status"].astype(str)

    y_min = plot_df["single_facet_transmission_dB"].min() - plot_df["single_facet_pdl_dB"].max() - 0.5
    y_max = max(0.0, plot_df["single_facet_transmission_dB"].max())

    ncols = len(plot_df["br_at_cryo"].unique())
    fig, ax = plt.subplots(nrows=1, ncols=ncols, figsize=(6.4, 4.8), sharey=True)
    ax = np.atleast_1d(ax)

    def concat_strs(x):
        return 'fibers ' + ", ".join([str(s) for s in sorted(x)])

    for colidx, ((br_at_cryo,), subdf) in enumerate(plot_df.groupby(["br_at_cryo"])):
        for _, ((fau_cFAU_name,), subsubdf) in enumerate(subdf.groupby(["fau_cFAU_name"])):

            # quickest way to get rid of double rows
            subdf_p = pd.pivot_table(
                subsubdf,
                index=["opt_path_id"],
                values=['single_facet_transmission_dB', "single_facet_pdl_dB", "fau_cFAU_fiber_index"],
                aggfunc=["mean", concat_strs, "min"],
                observed=True
            )

            subdf_p_plot = subdf_p[[('mean', 'single_facet_transmission_dB'), ('mean', 'single_facet_pdl_dB'),
                                    ('concat_strs', 'fau_cFAU_fiber_index'), ('min', 'fau_cFAU_fiber_index')]]
            subdf_p_plot = subdf_p_plot.sort_values(('min', 'fau_cFAU_fiber_index'))

            xax = subdf_p_plot[('min', 'fau_cFAU_fiber_index')]

            label = "TE"
            if fau_cFAU_name:
                label += f" - {fau_cFAU_name}"
            ax[colidx].plot(xax, subdf_p_plot[('mean', 'single_facet_transmission_dB')], marker='s', ms=4, label=label)

            label = "TM"
            if fau_cFAU_name:
                label += f" - {fau_cFAU_name}"
            ax[colidx].plot(
                xax, subdf_p_plot[('mean', 'single_facet_transmission_dB')] - subdf_p_plot[('mean', 'single_facet_pdl_dB')],
                marker='s', ls='--', ms=4, label=label)

            ax[colidx].set_xticks(xax)
            ax[colidx].set_xticklabels(subdf_p_plot[('concat_strs', 'fau_cFAU_fiber_index')], rotation=90)
        ax[colidx].set_title(f"PCL of {br_at_cryo}", fontsize=10)
        ax[colidx].set_ylim([y_min, y_max])
        ax[colidx].legend(title='polarization')

    ax[0].set_ylabel("single facet transmission [dB]")

    fig.tight_layout()

    #
    # supplementary plot: overimposed spectra
    #

    sup_plots = {}
    for (brnr, cryo_status), subdf in output_df.groupby(['subassembly_number', 'cryo_status']):

        fig_spectra, ax = plt.subplots(nrows=1, ncols=1, figsize=(12, 4.8))

        for measid in subdf["measurement_id"].unique():

            df = raw_dfs[measid]
            wavelength_column = 'wavelength_nm' if 'wavelength_nm' in df.columns else 'dut_wavelength_nm'

            meas_info = subdf.loc[subdf["measurement_id"] == measid].iloc[0]

            for pol, subsubdf in df.groupby('polarization'):
                ax.plot(
                    subsubdf[wavelength_column],
                    subsubdf['insertion_loss_dB'],
                    label=str(meas_info["opt_path_name"]) + f' ({pol})'
                )

        ax.set_ylabel("fiber-to-fiber loss [dB]")
        ax.set_xlabel("wavelength [nm]")
        ax.legend(title="optical paths", bbox_to_anchor=(1.0, 1.0))
        ax.set_title(f'Overimposed Spectra for {brnr} at {cryo_status} in PCL Run #{global_meta["run_id"]}')
        fig_spectra.tight_layout()

        sup_plots[f'overimposed spectra of {brnr} at {cryo_status}'] = matplotlib_fig_to_png(fig_spectra)

    #
    # assemble output
    #

    return AnalysisFunctionOutput(
        output=global_outputs,
        meta=global_meta,
        summary_plot=matplotlib_fig_to_png(fig),
        supplementary_plots=sup_plots,
        run_id=run_id,
    )
