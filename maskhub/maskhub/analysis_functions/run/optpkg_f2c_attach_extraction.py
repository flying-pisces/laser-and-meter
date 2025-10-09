# author: Marco Eppenberger
# date: 7/29/24
# (c) PsiQuantum, 2024


from enum import Enum, auto
from typing import Iterable, Optional

from sqlalchemy import select
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.offsetbox import AnchoredText

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.constants import SIGNAL_WAVELENGTH_NM
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png

ORDERED_PACKAGING_STEPS = ["dry aligned", "wet aligned", "uv cured", "air cured", "baked", "generic"]

KNOWN_DIE_SERIAL_NUMBERS = {  # please lord forgive me for I have sinned
    "BR-392": "7D6W7271SOH2.-2.3.E",
    "BR-401": "7D6XD198SOD1.0.-2.E",
    "BR-407": "04-155a-4.0.1.E",
    "BR-404": "7D6W7265SOF0.-2.-2.E",
    "BR-403": "7D6W7265SOF0.-2.0.E",
    "BR-386": "88GME319SVA3.1.-2.A",
    "BR-387": "88GME319SVA3.2.0.A",
    "BR-395": "88GME220SVE3.0.1.A",
    "BR-393": "88GME220SVE3.-1.0.B",
    "BR-394": "88GME220SVE3.-1.1.B",
    "BR-388": "7D6W7271SOH2.2.3.G",
    "BR-384": "04-155a-4.1.-1.E",
    "BR-396": "88GME220SVE3.1.0.A",
    "BR-385": "04-155a-4.1.1.E",
    "BR-409": "04-155a-4.-1.1.E",
    "BR-391": "7D6W7271SOH2.-1.3.E",
    "BR-402": "7D6XD198SOD1.1.-1.E",
    "BR-408": "04-155a-4.0.-1.E",
}


class AttachType(Enum):
    f2f = auto()
    f2c = auto()
    c2c = auto()


def get_packaging_step_from_measurement(measurement):
    """
    Helper function to extract the optical packagin step from an uploaded measurement. Depending which software was used
    to acquire the measurement, different meta data fields need to be regarded. The valid optical packaging steps are
    described in the constant `ORDERED_PACKAGING_STEPS`.

    Args:
        measurement (models.Measurement): measurement to extract the optical packaging step info from

    Raises:
        ValueError: if the packaging step cannot be deduced from the measurement's meta data

    Returns:
        the packaging step string-constant identified for this measurement
    """

    test_meta = measurement.test_meta

    allowed_pkg_steps = ORDERED_PACKAGING_STEPS
    allowed_pkg_steps_keys = [s.split(" ")[0] for s in allowed_pkg_steps]

    pkg_step = None

    # from OCAW uploader
    if "packaging process step" in test_meta:
        state_key_in_str = [
            int(state_key in str(test_meta["packaging process step"]).strip().lower())
            for state_key in allowed_pkg_steps_keys
        ]
        if sum(state_key_in_str) != 1:
            raise ValueError(
                f"Packaging process step in test_meta of measurement {measurement.id} does not "
                "uniquely identify packaging step."
            )
        else:
            pkg_step = allowed_pkg_steps[state_key_in_str.index(1)]

    # from MaskHub uploader for LabExT
    elif "user plot label" in test_meta:
        state_key_in_str = [
            int(state_key in str(test_meta["user plot label"]).strip().lower()) for state_key in allowed_pkg_steps_keys
        ]
        if sum(state_key_in_str) != 1:
            raise ValueError(
                f"Plot label field in test_meta of measurement {measurement.id} does not uniquely identify packaging "
                "step."
            )
        else:
            pkg_step = allowed_pkg_steps[state_key_in_str.index(1)]

    # expected metadata fields not present
    else:
        raise ValueError(
            f"Cannot uniquely identify packaging step for measurement {measurement.id}. Ignoring measurement."
        )

    return pkg_step


class NamedOpticalPathSegment:
    def __init__(self, name, segment):
        self.name = name
        self.segment = segment
        self.type = type(segment)


def retrieve_sorted_optical_path_objects(opt_path_id):
    """
    Helper function to retrieve an ordered list of Fibers/Ports in an optical path.

    Args:
        opt_path_id (int): optical path id for which the objects should be retrieved

    Raises:
        ValueError: if the optical path has no segments

    Returns:
        list of models.Port and models.Fiber objects in order in the optical path
    """

    query = (
        select(models.optical_path_segment_association)
        .where(models.optical_path_segment_association.c.optical_path_id == opt_path_id)
        .order_by(models.optical_path_segment_association.c.order)
    )
    results = models.db.session.execute(query)

    data = results.fetchall()

    if len(data) < 1:
        raise RuntimeError(f"Optical path id #{opt_path_id} does not have associated segments.")

    # let's make sure that we can handle changes in column orders
    column_names = list(results.keys())
    port_col_idx = column_names.index("port_id")
    fiber_col_idx = column_names.index("fiber_id")
    order_col_idx = column_names.index("order")
    meta_col_index = column_names.index("meta")

    # assert that returned optical path segments are ordered
    orders = [d[order_col_idx] for d in data]
    if sorted(orders) != orders:
        raise ValueError("Orders are not sorted. This is a coding error and should not happen.")

    # download port / fiber objects
    sorted_segments = []
    sorted_ports = []
    sorted_fibers = []

    for row in data:
        port_id = row[port_col_idx]
        fiber_id = row[fiber_col_idx]
        meta = row[meta_col_index]
        name = meta.get('attach_unit_name')

        if port_id is not None:
            port = models.db.session.get(models.Port, port_id)
            sorted_segments.append(NamedOpticalPathSegment(name, port))
            sorted_ports.append(port)
        elif fiber_id is not None:
            fiber = models.db.session.get(models.Fiber, fiber_id)
            sorted_segments.append(NamedOpticalPathSegment(name, fiber))
            sorted_fibers.append(fiber)
        else:
            raise ValueError(
                "Optical port segment has both port and fiber id as None and is hence an invalid segment. "
                "Fix optical path!"
            )

    opt_path = models.db.session.get(models.OpticalPath, opt_path_id)

    return sorted_segments, sorted_fibers, sorted_ports, opt_path


def get_IO_fibers_from_opt_path(opt_path_id):
    """
    Helper function to retrieve the first and last models.Fiber in an optical path with the given id.
    """
    _, ordered_fibers, _, _ = retrieve_sorted_optical_path_objects(opt_path_id)
    if len(ordered_fibers) >= 2:
        inp_fiber = ordered_fibers[0]
        oup_fiber = ordered_fibers[-1]
    else:
        raise RuntimeError(
            f"Less than 2 fibers in optical path #{opt_path_id}! Cannot analyze edge coupler loss."
        )
    return inp_fiber, oup_fiber


def get_cFAU_from_opt_path(opt_path_id):
    """
    Helper function to retrieve an ordered list of Fibers/Ports in an optical path.

    Args:
        opt_path_id (int): optical path id for which the I/O FAU should be returned

    Raises:
        ValueError: if the cFAU used in first and last fiber in the optical path is not unique

    Returns:
        the models.FiberArrayUnit for the first and last fiber of this optical path
    """
    inp_fiber, oup_fiber = get_IO_fibers_from_opt_path(opt_path_id)
    all_cFAU_ids = set([fiber.fau.id for fiber in [inp_fiber, oup_fiber]])
    if len(all_cFAU_ids) != 1:
        raise ValueError(f"Optical path id #{opt_path_id} comprises more than one FAU! Cannot continue.")
    return models.db.session.get(models.FiberArrayUnit, all_cFAU_ids.pop())


def average_range_of_spectrum(wavelengths_nm, loss_dB, extraction_point_nm, averaging_bandwidth_nm):
    """
    Helper function to extract the transmission value of a spectrum at a given wavelength with averaging.
    """
    if averaging_bandwidth_nm is not None:
        avg_mask_low = wavelengths_nm > extraction_point_nm - averaging_bandwidth_nm / 2
        avg_mask_up = wavelengths_nm < extraction_point_nm + averaging_bandwidth_nm / 2
        avg_mask = np.logical_and(avg_mask_low, avg_mask_up)
        if np.sum(avg_mask) < 1:
            raise ValueError("Desired extraction wavelength not in measurement.")
        return np.average(loss_dB[avg_mask]), int(np.sum(avg_mask))
    else:
        pick_idx = np.argmin(np.abs(wavelengths_nm - extraction_point_nm))
        return float(loss_dB[pick_idx]), 1


def find_keys_in_dicts(list_of_dicts: Iterable[dict], *keys_paths: Iterable[tuple]):
    """
    Helper function to gather information from a list of dicts at a given key path. Returns [None] if
    no value can be found.
    """
    output_value = []

    for search_dict in list_of_dicts:
        for keys_path in keys_paths:
            try:
                d = search_dict
                for k in keys_path:
                    d = d[k]
                output_value.append(d)
            except (KeyError, TypeError):
                continue

    return output_value


def get_subdie_mask_from_ports(ports):
    """ populates: subdie_name, subdie_mhid, subdie_MES_id, mask_mhid, mask_name in return dictionary """
    ports_types = set([type(p) for p in ports])
    if (len(ports_types) != 1) or (ports_types.pop() is not models.Port):
        raise ValueError("Not all input objects to 'get_subdie_mask_from_ports' are of type models.Port. "
                         "Cannot continue.")

    unique_subdies = set([p.subdie for p in ports])
    if len(unique_subdies) != 1:
        raise ValueError(
            "Not all interface ports of the optical paths in all measurements start at the "
            "same subdie. Cannot continue."
        )
    unique_subdie = unique_subdies.pop()
    return_dict = {}
    return_dict["subdie_name"] = unique_subdie.name
    return_dict["subdie_mhid"] = unique_subdie.id
    return_dict["subdie_MES_id"] = unique_subdie.mes_id
    return_dict["mask_mhid"] = unique_subdie.mask.id
    return_dict["mask_name"] = unique_subdie.mask.name
    return return_dict


def get_wafer_die_from_chipsn(unique_die_sn):
    """ populates chip_sn, wafer_name, wafer_mhid, die_x, die_y, die_mhid in return dictionary """
    return_dict = {}
    warn_message = None
    return_dict['chip_sn'] = unique_die_sn

    die_sn_parts = unique_die_sn.split(".")
    if len(die_sn_parts) < 4:
        warn_message = f"Die serial number f{unique_die_sn} cannot be split into wafer/die information by splitting " \
                       "on .-character. Unable to link wafer/die on MH."
        return return_dict, warn_message
    wafer_name = ".".join(die_sn_parts[0:-3])
    die_x = int(die_sn_parts[-3])
    die_y = int(die_sn_parts[-2])

    return_dict["wafer_name"] = wafer_name
    wafers_on_mh_matching_name = models.Wafer.query.filter(models.Wafer.name == wafer_name).all()
    if len(wafers_on_mh_matching_name) != 1:
        warn_message = f"Multiple or no wafers found on MH with name=={wafer_name}. Unable to link wafer/die on MH."
        return_dict["wafer_mhid"] = None
        return_dict["die_x"] = die_x
        return_dict["die_y"] = die_y
        return_dict["die_mhid"] = None
    else:
        return_dict["wafer_mhid"] = wafers_on_mh_matching_name[0].id
        dies = (
            models.Die.query.join(models.Wafer)
            .filter(models.Wafer.name == wafer_name)
            .filter(models.Die.x == die_x)
            .filter(models.Die.y == die_y)
            .all()
        )
        if len(dies) > 1:
            warn_message = f"Multiple dies found on MH associated with wafer name=={wafer_name} and at x={die_x}," \
                           f"y={die_y}. Unable to link die on MH."
            return return_dict, warn_message
        elif len(dies) == 1:
            return_dict["die_x"] = dies[0].x
            return_dict["die_y"] = dies[0].y
            return_dict["die_mhid"] = dies[0].id
        else:
            return_dict["die_x"] = die_x
            return_dict["die_y"] = die_y
            return_dict["die_mhid"] = None
    return return_dict, warn_message


def find_chipsn_from_measurements(measurements):
    unique_chip_sns = set(
        find_keys_in_dicts(
            [m.test_meta for m in measurements],
            ("device", "parameters", "Die"),  # LabExT uploader
            ("die container",),  # OCAW uploader, older version
            ("die", "container_name"),  # OCAW uploader
        )
    )
    if len(unique_chip_sns) > 1:
        raise ValueError("Not all measurements are registered to the same die serial number. Cannot continue.")
    elif len(unique_chip_sns) == 1:
        unique_chip_sn = unique_chip_sns.pop()
    else:
        unique_chip_sn = None
    return unique_chip_sn


def find_chipsn_from_subassembly_name(subassembly_name):
    """ tries to find the unique, single new sample chip serial number from recorded subassembly optical packaging steps """

    # find all measurements of the subassembly in the optical packaging project
    # our relevant cured measurement are surely in this set
    found_previous_optpkg_measurements = models.Measurement.query.join(models.Run) \
        .join(models.Subassembly) \
        .join(models.Project) \
        .filter(models.Subassembly.name == subassembly_name) \
        .filter(models.Project.name == "Optical Packaging") \
        .filter(models.Run.name.contains(subassembly_name)) \
        .filter(models.Measurement.type == 'Spectrum') \
        .filter(models.Measurement.is_bad == False).all()

    # find the measurements that are actually indication of an after-cured spectrum
    previous_after_cure_measurements = []
    for m in found_previous_optpkg_measurements:
        try:
            pkg_step = get_packaging_step_from_measurement(m)
        except ValueError:
            continue
        if 'cured' in pkg_step.lower():
            previous_after_cure_measurements.append(m)

    # use the helper function to finally extract chip serial number
    if previous_after_cure_measurements:
        return find_chipsn_from_measurements(previous_after_cure_measurements)
    else:
        return None


#
# Optical Packaging Data Analysis
#


def optpkg_f2c_attach_extraction(
    run_id: int,
    target_wavelength_analysis_nm: Optional[float] = SIGNAL_WAVELENGTH_NM,  # [nm]
    averaging_bandwidth_nm: Optional[float] = 0.2,  # [nm]
) -> AnalysisFunctionOutput:
    """
    Extracts optical loss values for measurements taken during the edge-coupling attach processes of optical packaging.
    This optical packaging step is called "SA-EC F2C Attach" or "SA-EC C2C Attach" as defined by the
    System Build & Validation department.

    Args:
        run_id (int): run ID which includes all measurements from one cFAU-to-Chip attach process execution
        target_wavelength_analysis_nm (float or None): wavelength at which the optical loss should be extracted, set to
          None to take the wavelength used during process
        averaging_bandwidth_nm (float or None): span around the target wavelength over which the spectra should be
          averaged to extract the loss number, set to None to take nearest value

    Raises:
        ValueError: if given analysis parameters are out of allowed range
        ValueError: if any inconsistency in the metadata is detected between the measurements in the run

    Returns:
        The extracted insertion loss numbers at the target wavelength at different steps of the optical packaging
        process.

        The :code:`meta` fields are specified as follows: ::

            {
                'warnings': List[str],                  # warnings from algorithm execution, observe these carefully!
                'run_id': int,                          # id of the run analysed
                'uploader_software': str,               # software used to upload this run
                'OCAW_procedure': str,                  # procedure name used for OCAW during attach
                'timestamp_build_start': str,           # approximate timestamp when the FAU attach process was started
                'timestamp_build_end': str,             # approximate timestamp when the FAU attach process ended
                'operator_name': str,                   # name of the operator executing the process
                'station_id': int,                      # MaskHub ID of the station at which the process was executed
                'station_name': str,                    # human readable name of the station
                'subassembly_number': str,              # serial number of the subassembly ("BR-xxx" or "SA-xxx")
                'subassembly_mhid': int,                # MaskHub ID of the subassembly
                'SAR_number': str,                      # subassembly request number
                'SAR_mhid': int,                        # MaskHub ID of subassembly request
                'SAR_description': str,                 # human readable description of the SAR
                'SAD_number': str,                      # subassembly definition number
                'SAD_mhid': int,                        # MaskHub ID of subassembly definition
                'SAD_description': str,                 # human readable description of the SAD
                'build_workflow_step_name': str,        # MES-extracted workflow step name
                'f2c_or_c2c': str,                      # is this a chip-to-chip or fiber-to-chip process? (or f2f)
                'target_wavelength_coupling_nm': float, # wavelength at which transmission was optimized during process
                'target_wavelength_analysis_nm': float, # wavelength at which transmission data was extracted
                'averaging_bandwidth_nm': float,        # span over which transmission data was averaged
                'curing_trace_min_to_max_dB': float,    # loss variation exhibited during curing
                'curing_trace_final_to_max_dB': float,  # excess loss betweeen best coupling and final value at curing
                'measurement_ids': List[int],           # list of measurement IDs evaluated

                # cFAU product details (f2c and f2f)
                'cFAU_model_number': str,   # vendor-provided model number of the cFAU used
                'cFAU_serial_number': str,  # vendor-provided serial number of the cFAU used

                # PsiQ-FAU product details (c2c only)
                'psiqfau_product_product': str,  # product name from MES of used PsiQ-FAU
                'psiqfau_container_name': str,   # build number of PsiQ-FAU build

                # sample die related stuff  (f2c, f2f and c2c)
                'sample_subdie_name': str,    # name of subdie of sample chip
                'sample_subdie_mhid': int,    # MaskHub ID of subdie of sample chip
                'sample_subdie_MES_id': str,  # MES subdie id, a single letter, of sample chip
                'sample_mask_mhid': int,      # MaskHub ID of mask containing subdie of sample chip
                'sample_mask_name': str,      # human readable name of mask of sample chip
                'sample_chip_sn': str,        # unique sample chip serial number
                'sample_wafer_name': str,     # wafer id containing said sample chip
                'sample_wafer_mhid': int,     # MaskHub ID of the wafer of sample (if wafer in MaskHub database)
                'sample_die_x': int,          # x-coordinate of die on wafer containing sample chip
                'sample_die_y': int,          # y-coordinate of die on wafer containing sample chip
                'sample_die_mhid': int,       # MaskHub ID of the die containing sample chip (if found in MH)

                # PsiQ-FAU die related stuff  (c2c only)
                'psiqfau_subdie_name': str,    # name of subdie of psiq-fau chip
                'psiqfau_subdie_mhid': int,    # MaskHub ID of subdie of psiq-fau chip
                'psiqfau_subdie_MES_id': str,  # MES subdie id, a single letter, of psiq-fau chip
                'psiqfau_mask_mhid': int,      # MaskHub ID of mask containing subdie of psiq-fau chip
                'psiqfau_mask_name': str,      # human readable name of mask of psiq-fau chip
                'psiqfau_chip_sn': str,        # unique psiq-fau chip serial number
                'psiqfau_wafer_name': str,     # wafer id containing said psiq-fau chip
                'psiqfau_wafer_mhid': int,     # MaskHub ID of the wafer of psiq-fau (if wafer in MaskHub database)
                'psiqfau_die_x': int,          # x-coordinate of die on wafer containing psiq-fau chip
                'psiqfau_die_y': int,          # y-coordinate of die on wafer containing psiq-fau chip
                'psiqfau_die_mhid': int,       # MaskHub ID of the die containing psiq-fau chip (if found in MH)

            }

        The :code:`output` field is a dict-of-lists representing a dataframe/table with the exctracted insertion loss
        numbers for all optical paths at the different optical packaging stages ::

            {
                'measurement_id': int,                              # MaskHub ID of the measurement of this row
                'timestamp': str,                                   # timestamp of when measurement was taken
                'opt_path_id': int,                                 # MaskHub ID of the optical path of this row
                'opt_path_name': str,                               # human readable name of the optical path
                'fau_cFAU_fiber_id': int,                           # (f2c only) MaskHub ID of the fiber in cFAU
                'fau_cFAU_fiber_index': int,                        # (f2c only) FAU channel
                'fau_psiqfau_ec_port_id': int,                      # (c2c only) MaskHub ID of the subdie port
                'fau_psiqfau_ec_port_group_name': str,              # (c2c only) port group name of the involved port
                'fau_psiqfau_ec_index': int,                        # (c2c only) edge coupler index in said port group
                'sample_ec_port_id': int,                           # MaskHub ID of the subdie port / edge coupler
                'sample_ec_port_group_name': str,                   # port group name of the involved port
                'sample_ec_index': int,                             # edge coupler index in said port group
                'packaging_step': str,                              # packaging step at which loss was measured
                'has_setup_reference': bool,                        # indication if setup baseline is available
                'spectra_samples_averaged': int,                    # how many spectrum samples were averaged
                'unreferenced_single_facet_transmission_dB': float, # total loss (incl. setup) at target WL
                'single_facet_transmission_dB': float,              # calibrated DUT loss at target WL
                'diff_to_prev_proc_step_dB': float,                 # difference to previous process step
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

    # uploader software
    if 'labext' in str(run.description).lower():
        global_meta["uploader_software"] = "LabExT"
        global_meta["OCAW_procedure"] = "unknown"
    elif 'ocaw' in str(run.description).lower():
        global_meta["uploader_software"] = "OCAW"
        global_meta["OCAW_procedure"] = run.config.get("procedure", "unknown")
    else:
        raise ValueError("Unknown software uploaded this run. Cannot continue.")

    # pre-filter measurements
    relevant_spectra_measurements = []
    for measurement in run.measurements:

        if measurement.is_bad:
            global_meta["warnings"].append(f"Ignoring measurement #{measurement.id} as it is flagged as bad.")
            continue

        # we need scans of type spectrum - we acquire these during optical building
        if measurement.type != "Spectrum":
            global_meta["warnings"].append(f"Ignoring measurement #{measurement.id} for coupling loss evaluation "
                                           "as its not of type spectrum.")
            continue

        # retrieve packaging step
        try:
            get_packaging_step_from_measurement(measurement)
        except ValueError as e:
            global_meta["warnings"].append(
                f"Cannot determine packaging step for measurement #{measurement.id}: {str(e)} Ignoring "
                "measurement for loss evaluation."
            )
            continue

        # access optical path
        if measurement.optical_path_id is None:
            global_meta["warnings"].append(
                f"Measurement #{measurement.id}: does not have an optical path associated. Ignoring "
                "measurement for loss evaluation."
            )
            continue

        # make sure optical path is not disallowed for optical packaging
        if measurement.optical_path.meta is not None:
            if measurement.optical_path.meta.get("use_for_optpkg_attach", True) == False:
                global_meta["warnings"].append(
                    f"Optical path #{measurement.optical_path_id} is flagged as disallowed for optical packaging. "
                    f"Ignoring measurement  #{measurement.id} for loss evaluation."
                )
                continue

        relevant_spectra_measurements.append(measurement)

    if not relevant_spectra_measurements:
        raise ValueError(
            f"Did not find any good measurements of type Spectra with correct packaging steps in run #{run_id}."
        )

    # timestamps
    timestamp_key = [k for k in relevant_spectra_measurements[0].test_meta.keys()
                     if "timestamp_iso" in k.replace(" ", "_")][0]
    all_meas_ts = pd.Series(pd.to_datetime([m.test_meta[timestamp_key] for m in relevant_spectra_measurements]))
    global_meta["timestamp_build_start"] = str(all_meas_ts.min())
    global_meta["timestamp_build_end"] = str(all_meas_ts.max())

    # run config version distinction
    run_settings = {}
    if run.config is not None:
        if "run settings" in run.config:
            run_settings = run.config["run settings"]  # case OCAW uploader
        elif "run_settings" in run.config:
            run_settings = run.config["run_settings"]  # case OCAW uploader, old version

    # operator
    if "Operator Name" in run_settings:
        global_meta["operator_name"] = run_settings["Operator Name"]  # case OCAW uploader
    else:
        global_meta["operator_name"] = run.name.split("-")[-1].strip()  # case LabExT uploader
        global_meta['warnings'].append(
            "Operator name was not read from run.config - using run name postfix."
        )

    # setup/station
    unique_station_ids = set([m.teststation.id for m in relevant_spectra_measurements])
    if len(unique_station_ids) != 1:
        raise ValueError(f"Not all measurements in run #{run.id} are from same teststation. Cannot continue.")
    global_meta["station_id"] = relevant_spectra_measurements[0].teststation.id
    global_meta["station_name"] = relevant_spectra_measurements[0].teststation.name

    # BR / SAR info
    subassemblies = set([m.subassembly for m in relevant_spectra_measurements])
    if len(subassemblies) != 1:
        raise ValueError(
            f"Multiple different or no builds associated in measurements for run #{run_id}. Cannot continue."
        )
    subassembly = subassemblies.pop()
    global_meta["subassembly_number"] = str(subassembly.name).strip()
    global_meta["subassembly_mhid"] = subassembly.id
    global_meta["SAR_number"] = str(subassembly.subassembly_request.name).strip()
    global_meta["SAR_mhid"] = subassembly.subassembly_request.id
    global_meta["SAR_description"] = str(subassembly.subassembly_request.description).strip()
    global_meta["SAD_number"] = str(subassembly.subassembly_request.subassembly_definition.name).strip()
    global_meta["SAD_mhid"] = subassembly.subassembly_request.subassembly_definition.id
    global_meta["SAD_description"] = str(subassembly.subassembly_request.subassembly_definition.description).strip()

    # subassembly step
    all_subassembly_steps = set(
        find_keys_in_dicts(
            [m.test_meta for m in relevant_spectra_measurements],
            ("device", "parameters", "build_step"),  # LabExT uploader
            ("build request", "build step"),  # OCAW uploader, old version
            ("build request", "build_step"),  # OCAW uploader
        )
    )
    if len(all_subassembly_steps) > 1:
        raise ValueError(
            f"Multiple different subassembly workflow steps in measurements for run #{run_id} found. Cannot continue."
        )
    elif len(all_subassembly_steps) == 1:
        global_meta["build_workflow_step_name"] = all_subassembly_steps.pop()
    else:
        global_meta["build_workflow_step_name"] = None
        global_meta["warnings"].append("No subassembly step information found in run / measurements.")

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

            counterparts = [m.sorted_op_segments[sample_in_port_idx - 1], m.sorted_op_segments[sample_out_port_idx + 1]]
            if all(cp.type is models.Fiber for cp in counterparts):
                m.attach_type = AttachType.f2c
            elif all(cp.type is models.Port for cp in counterparts):
                m.attach_type = AttachType.c2c
            else:
                raise ValueError(f"Attach counter parts in optical path #{m.optical_path_id} are not all of the same "
                                 "type. Cannot determine f2c or c2c.")
            m.fau_opseg_1, m.fau_opseg_2 = counterparts

        elif len(m.sorted_op_segments) == 4:
            # if the metadata key "f2c_analysis_sample_segments_indices" is not present, we assume f2c if there
            # are four elements in the optical path (legacy data)
            m.attach_type = AttachType.f2c
            m.fau_opseg_1, m.sample_opseg_1, m.sample_opseg_2, m.fau_opseg_2 = m.sorted_op_segments

        elif len(m.sorted_op_segments) == 2:
            # if the metadata key "f2c_analysis_sample_segments_indices" is not present, we assume f2f if there
            # are two elements in the optical path
            m.attach_type = AttachType.f2f
            m.fau_opseg_1, m.fau_opseg_2 = m.sorted_op_segments
            m.sample_opseg_1 = None
            m.sample_opseg_2 = None

        else:
            raise ValueError(f"Cannot identify attach type from optical path #{m.optical_path_id} assoc. with "
                             f"measurement #{m.id}. Cannot continue.")

    attach_type_set = set([m.attach_type for m in relevant_spectra_measurements])
    if len(attach_type_set) != 1:
        debug_dict = {m.id: m.attach_type for m in relevant_spectra_measurements}
        raise ValueError(f"Not all measurements have the same attach type identified from their optical path. "
                         f"Debug info: {str(debug_dict)} Cannot continue.")
    this_attach_type = attach_type_set.pop()
    global_meta['f2c_or_c2c'] = this_attach_type.name

    # optical props
    if "Target Wavelength" in run_settings:
        cpl_target_wl = run_settings["Target Wavelength"]
        global_meta["target_wavelength_coupling_nm"] = cpl_target_wl
        if target_wavelength_analysis_nm is None:
            target_wavelength_analysis_nm = cpl_target_wl
    else:
        global_meta["warnings"].append("Target wavelength at coupling not extracted from run config.")
        global_meta["target_wavelength_coupling_nm"] = None

    if target_wavelength_analysis_nm is None:
        raise ValueError(
            "Argument target_wavelength_analysis_nm is None but coupling target wavelength was not deduced "
            "from run metadata. Cannot continue."
        )
    global_meta["target_wavelength_analysis_nm"] = target_wavelength_analysis_nm
    global_meta["averaging_bandwidth_nm"] = averaging_bandwidth_nm

    # cFAU info (f2c or f2f)
    if (this_attach_type == AttachType.f2c) or (this_attach_type == AttachType.f2f):
        faus = set([get_cFAU_from_opt_path(m.optical_path_id).name for m in relevant_spectra_measurements])
        if len(faus) != 1:
            raise ValueError(
                f"Multiple or no FAUs on MH associated with the measurements in run #{run_id}. Cannot continue."
            )
        global_meta["cFAU_model_number"] = faus.pop()

        fau_sns = find_keys_in_dicts(
                    [m.test_meta for m in relevant_spectra_measurements],
                    ("device", "parameters", "serial_number"),  # LabExT uploader
                    ("fau serial number",),  # OCAW uploader
                    )
        fau_sns_types = set([type(sn) for sn in fau_sns])
        if (len(fau_sns_types) != 1):
            raise ValueError(f"FAU serial number information type is not all equal for f2c run #{run_id}. "
                             "Cannot continue.")

        fau_sns = set(fau_sns)
        if len(fau_sns) > 1:
            raise ValueError(
                f"Multiple different or no FAU serial number strings in measurements for run #{run_id} found. "
                "Cannot continue."
            )
        elif len(fau_sns) == 1:
            global_meta["cFAU_serial_number"] = fau_sns.pop()
        else:
            global_meta["cFAU_serial_number"] = None
            global_meta["warnings"].append("No cFAU serial number found in run / measurements.")
    else:
        global_meta["cFAU_model_number"] = None
        global_meta["cFAU_serial_number"] = None

    # PsiQ-FAU info (c2c only)
    if this_attach_type == AttachType.c2c:
        all_pns = set(
            find_keys_in_dicts(
                [m.test_meta for m in relevant_spectra_measurements],
                ("fau serial number", "product_name"))
        )
        if len(all_pns) > 1:
            raise ValueError("Not all measurements have same psiq-fau product name indicated in meta data. "
                             "Cannot continue.")
        elif len(all_pns) == 1:
            global_meta["psiqfau_product_product"] = all_pns.pop()
        else:
            global_meta["psiqfau_product_product"] = None

        all_cns = set(
            find_keys_in_dicts(
                [m.test_meta for m in relevant_spectra_measurements],
                ("fau serial number", "container_name"))
        )
        if len(all_cns) > 1:
            raise ValueError("Not all measurements have same psiq-fau container names indicated in meta data. "
                             "Cannot continue.")
        elif len(all_cns) == 1:
            global_meta["psiqfau_container_name"] = all_cns.pop()
        else:
            global_meta["psiqfau_container_name"] = None
    else:
        global_meta["psiqfau_product_product"] = None
        global_meta["psiqfau_container_name"] = None

    # sample subdie / mask - assumes that all optical path segments in the sample are Port type
    global_meta["subdie_name"] = None
    global_meta["subdie_mhid"] = None
    global_meta["subdie_MES_id"] = None
    global_meta["mask_mhid"] = None
    global_meta["mask_name"] = None
    all_sample_ports = [m.sample_opseg_1.segment for m in relevant_spectra_measurements]
    all_sample_ports.extend([m.sample_opseg_2.segment for m in relevant_spectra_measurements])
    if any(x is not None for x in all_sample_ports):
        sample_mask_info = get_subdie_mask_from_ports(all_sample_ports)
        for k, v in sample_mask_info.items():
            global_meta['sample_' + k] = v

    # sample die / wafer
    global_meta['sample_chip_sn'] = None
    global_meta["sample_wafer_name"] = None
    global_meta["sample_wafer_mhid"] = None
    global_meta["sample_die_x"] = None
    global_meta["sample_die_y"] = None
    global_meta["sample_die_mhid"] = None
    if subassembly.name not in KNOWN_DIE_SERIAL_NUMBERS:
        unique_die_sn = find_chipsn_from_measurements(relevant_spectra_measurements)
    else:
        unique_die_sn = KNOWN_DIE_SERIAL_NUMBERS[subassembly.name]
        global_meta["warnings"].append(
            "Populating die serial number for sample die from constants defined in code. "
            "This should concern only the few first subassemblies w/o die meta data stored in measurements."
        )

    if this_attach_type != AttachType.f2f:
        if unique_die_sn is not None:
            sample_die_info, warn_message = get_wafer_die_from_chipsn(unique_die_sn)
            if warn_message is not None:
                global_meta['warnings'].append(warn_message)
            for k, v in sample_die_info.items():
                global_meta['sample_' + k] = v
        else:
            global_meta["warnings"].append(
                "No die serial number found in run / measurements. Unable to link to MH die or wafer!"
            )

    # PsiQ-FAU die related stuff  (c2c only)
    global_meta['psiqfau_subdie_name'] = None
    global_meta['psiqfau_subdie_mhid'] = None
    global_meta['psiqfau_subdie_MES_id'] = None
    global_meta['psiqfau_mask_mhid'] = None
    global_meta['psiqfau_mask_name'] = None
    global_meta['psiqfau_chip_sn'] = None
    global_meta['psiqfau_wafer_name'] = None
    global_meta['psiqfau_wafer_mhid'] = None
    global_meta['psiqfau_die_x'] = None
    global_meta['psiqfau_die_y'] = None
    global_meta['psiqfau_die_mhid'] = None
    if this_attach_type == AttachType.c2c:

        # PsiQ-FAU subdie / mask
        all_fau_ports = [m.fau_opseg_1.segment for m in relevant_spectra_measurements]
        all_fau_ports.extend([m.fau_opseg_2.segment for m in relevant_spectra_measurements])
        fau_mask_info = get_subdie_mask_from_ports(all_fau_ports)
        for k, v in fau_mask_info.items():
            global_meta['psiqfau_' + k] = v

        # PsiQ-FAU wafer / die
        if global_meta["psiqfau_container_name"] is not None:
            psiqfau_brnr = global_meta["psiqfau_container_name"]
            if psiqfau_brnr not in KNOWN_DIE_SERIAL_NUMBERS:
                chip_sn = find_chipsn_from_subassembly_name(psiqfau_brnr)
            else:
                chip_sn = KNOWN_DIE_SERIAL_NUMBERS[psiqfau_brnr]
                global_meta["warnings"].append(
                    "Populating die serial number for PsiQ-FAU from constants defined in code. "
                    "This should concern only the few first subassemblies w/o die meta data stored in measurements."
                )
            if chip_sn is not None:
                psiqfau_die_info, warn_message = get_wafer_die_from_chipsn(chip_sn)
                if warn_message is not None:
                    global_meta['warnings'].append(warn_message)
                for k, v in psiqfau_die_info.items():
                    global_meta['psiqfau_' + k] = v
            else:
                global_meta["warnings"].append("Unable to find chip serial number for psiq-fau build. "
                                               "Not populating psiq-fau wafer and die info.")

    #
    # per-facet data evaluation
    #

    # analyse associated measurements
    il_meas_data = []
    raw_dfs = {}
    for measurement in relevant_spectra_measurements:

        # retrieve packaging step
        try:
            this_pkg_step = get_packaging_step_from_measurement(measurement)
        except ValueError as e:
            global_meta["warnings"].append(
                f"Cannot determine packaging step for measurement #{measurement.id}: {str(e)} Ignoring measurement."
            )
            continue

        # retrieve optical path information
        opt_path_ids = set(
            find_keys_in_dicts(
                [measurement.test_meta],
                ("device", "parameters", "optical_path_id"),  # LabExT uploader
                ("optical path", "id"),  # OCAW uploader
            )
        )
        if len(opt_path_ids) != 1:
            global_meta["warnings"].append(
                f"Ignoring measurement #{measurement.id} as optical path id cannot be retrieved from test_meta."
            )
            continue
        opt_path_id = opt_path_ids.pop()
        if opt_path_id != measurement.optical_path_id:
            global_meta["warnings"].append(
                f"Ignoring measurement #{measurement.id} as optical path id from metadata does not match "
                "id of associated optical path in database."
            )
            continue

        # load data
        df = measurement_to_dataframe(measurement)
        raw_dfs[measurement.id] = df

        # determine ref/unref power:
        cols = list(df.columns)
        unref_col_mask = [1 if "unref" in c else 0 for c in cols]
        if sum(unref_col_mask) > 1:
            global_meta["warnings"].append(
                f"Measurement #{measurement.id} has more than one column which could be the unreferenced data. "
                f"Ignoring measurement."
            )
            continue
        elif sum(unref_col_mask) == 1:
            unref_col_name = cols[unref_col_mask.index(1)]
            ref_il_path, Navg = average_range_of_spectrum(
                wavelengths_nm=df["wavelength_m"] * 1e9,  # m to nm
                loss_dB=df["optical_power_dBm"],
                extraction_point_nm=target_wavelength_analysis_nm,
                averaging_bandwidth_nm=averaging_bandwidth_nm,
            )

            unref_il_path, _ = average_range_of_spectrum(
                wavelengths_nm=df["wavelength_m"] * 1e9,  # m to nm
                loss_dB=df[unref_col_name],
                extraction_point_nm=target_wavelength_analysis_nm,
                averaging_bandwidth_nm=averaging_bandwidth_nm,
            )
        elif sum(unref_col_mask) == 0:
            # no extra unreferenced data uploaded -> existing data in optical_power_dBm is unreferenced!
            unref_il_path, Navg = average_range_of_spectrum(
                wavelengths_nm=df["wavelength_m"] * 1e9,  # m to nm
                loss_dB=df["optical_power_dBm"],
                extraction_point_nm=target_wavelength_analysis_nm,
                averaging_bandwidth_nm=averaging_bandwidth_nm,
            )
            ref_il_path = None
        else:
            raise ValueError("Cannot determine ref/unref status of measurement. This is a coding error. Aborting.")

        if (this_attach_type != AttachType.f2f):

            #
            # output data buildup, f2c and c2c case
            #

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
                            "timestamp": pd.to_datetime(measurement.test_meta[timestamp_key]),
                            "opt_path_id": measurement.optical_path.id,
                            "opt_path_name": measurement.optical_path.name,
                            "fau_cFAU_fiber_id": None,
                            "fau_cFAU_fiber_index": None,
                            "fau_psiqfau_ec_port_id": None,
                            "fau_psiqfau_ec_port_group_name": None,
                            "fau_psiqfau_ec_index": None,
                            "sample_ec_port_id": sample_seg.id,
                            "sample_ec_port_group_name": sample_seg.port_group_name,
                            "sample_ec_index": sample_ec_index,
                            "packaging_step": this_pkg_step,
                            "has_setup_reference": ref_il_path is not None,
                            "spectra_samples_averaged": Navg,
                            "unreferenced_single_facet_transmission_dB": (
                                unref_il_path / 2 if unref_il_path is not None else None
                            ),
                            "single_facet_transmission_dB": ref_il_path / 2 if ref_il_path is not None else None,
                }
                if this_attach_type == AttachType.f2c:
                    # f2c case
                    this_row["fau_cFAU_fiber_id"] = fau_seg.id
                    this_row["fau_cFAU_fiber_index"] = fau_seg.channel
                else:
                    # c2c case
                    try:
                        fau_ec_index = int(fau_seg.name.split(".")[-1])
                    except ValueError:
                        global_meta["warnings"].append(
                            f"Cannot deduce ec index from port {str(fau_seg.name)} (#{str(fau_seg.id)}) "
                            f"in optical path #{str(measurement.optical_path.id)}."
                        )
                        fau_ec_index = None
                    this_row["fau_psiqfau_ec_port_id"] = fau_seg.id
                    this_row["fau_psiqfau_ec_port_group_name"] = fau_seg.port_group_name
                    this_row["fau_psiqfau_ec_index"] = fau_ec_index

                il_meas_data.append(this_row)

        else:

            #
            # output data buildup, f2f case
            #

            this_row = {
                "measurement_id": measurement.id,
                "timestamp": pd.to_datetime(measurement.test_meta[timestamp_key]),
                "opt_path_id": measurement.optical_path.id,
                "opt_path_name": measurement.optical_path.name,
                "fau_cFAU_fiber_id": measurement.fau_opseg_1.id,
                "fau_cFAU_fiber_index": measurement.fau_opseg_1.channel,
                "fau_psiqfau_ec_port_id": None,
                "fau_psiqfau_ec_port_group_name": None,
                "fau_psiqfau_ec_index": None,
                "sample_ec_port_id": None,
                "sample_ec_port_group_name": None,
                "sample_ec_index": None,
                "packaging_step": this_pkg_step,
                "has_setup_reference": ref_il_path is not None,
                "spectra_samples_averaged": Navg,
                "unreferenced_single_facet_transmission_dB": (
                    unref_il_path if unref_il_path is not None else None  # note, no /2!
                ),
                "single_facet_transmission_dB": ref_il_path if ref_il_path is not None else None,  # note, no /2!
            }

            il_meas_data.append(this_row)

    if not il_meas_data:
        raise ValueError(f"No measurements in run #{run_id} elgible for edge-coupling IL extraction. Cannot continue.")

    output_df = pd.DataFrame(il_meas_data)

    # post processing
    output_df["packaging_step"] = pd.Categorical(output_df["packaging_step"], ORDERED_PACKAGING_STEPS)
    if this_attach_type != AttachType.f2f:
        # sample ec index exists as we do have a chip involved
        output_df.sort_values(by=["packaging_step", "timestamp", "sample_ec_index"], inplace=True)
        output_df["diff_to_prev_proc_step_dB"] = output_df.groupby("sample_ec_port_id")[
            "unreferenced_single_facet_transmission_dB"
        ].diff()
    else:
        # sample ec index does not exist, so use fiber index to uniquely identify rows
        output_df.sort_values(by=["packaging_step", "timestamp", "fau_cFAU_fiber_index"], inplace=True)
        output_df["diff_to_prev_proc_step_dB"] = output_df.groupby("fau_cFAU_fiber_index")[
            "unreferenced_single_facet_transmission_dB"
        ].diff()

    output_df["timestamp"] = output_df["timestamp"].astype(str)  # make it JSON serializable

    # save results to outputs
    global_outputs.update(output_df.replace(np.nan, None).to_dict(orient="list"))
    global_meta["measurement_ids"] = output_df["measurement_id"].unique().tolist()

    #
    # extract curing process FOMs
    #

    live_view_traces = []
    for measurement in run.measurements:
        if (measurement.type == "Live Optical Power") and (not measurement.is_bad):
            live_view_traces.append(measurement)

    if len(live_view_traces) == 1:
        lvdata = measurement_to_dataframe(live_view_traces[0])
        global_meta['curing_trace_min_to_max_dB'] = \
            float(np.min(lvdata['transmission_dB']) - np.max(lvdata['transmission_dB']))
        global_meta['curing_trace_final_to_max_dB'] = \
            float(lvdata['transmission_dB'].to_numpy()[-1] - np.max(lvdata['transmission_dB']))
    else:
        global_meta['warnings'].append(
            "No or multiple 'Live Optical Power' measurements found in run. Skipping curing trace analysis."
        )
        global_meta['curing_trace_min_to_max_dB'] = None
        global_meta['curing_trace_final_to_max_dB'] = None

    #
    # output plot generation
    #

    plot_df = output_df.copy()
    is_referenced = all(output_df["has_setup_reference"].to_list())
    if is_referenced:
        il_col_name = "single_facet_transmission_dB"
    else:
        il_col_name = "unreferenced_single_facet_transmission_dB"
        global_meta["warnings"].append(
            "Data is unreferenced! "
            "Setup losses have not been accounted for in any reported absolute transmission values."
        )

    y_min = plot_df[il_col_name].min() - 1.0
    y_max = max(0.0, plot_df[il_col_name].max())
    ncols = len(plot_df["opt_path_name"].unique())

    fig, ax = plt.subplots(nrows=1, ncols=ncols, figsize=(6.4, 4.8), sharey=True)
    ax = np.atleast_1d(ax)

    for colidx, (opn, subdf) in enumerate(plot_df.groupby("opt_path_name")):

        # quickest way to get rid of double rows
        subdf_p = pd.pivot_table(subdf,
                                 index=["packaging_step"],
                                 values=[il_col_name, "diff_to_prev_proc_step_dB"],
                                 aggfunc=["mean"],
                                 observed=True)
        subdf_p.columns = subdf_p.columns.get_level_values(1)

        # bar plot, needs shifting in y due to bars not starting at 0
        x_vals = subdf_p.index
        y_vals = subdf_p[il_col_name]
        ax[colidx].bar(x_vals, y_vals - y_min, bottom=y_min)
        if (this_attach_type != AttachType.f2f):
            ax[colidx].set_title(
                opn + "\nEC indices " + ", ".join(subdf["sample_ec_index"].sort_values().unique().astype(str)), fontsize=10
            )
        else:
            ax[colidx].set_title(
                opn + f"\nFiber index {subdf['fau_cFAU_fiber_index'].iloc[0]}", fontsize=10
            )
        ax[colidx].set_ylim([y_min, y_max])
        for tick in ax[colidx].get_xticklabels():
            tick.set_rotation(45)

        # label individual bar values
        rects = ax[colidx].patches
        labels = [f"{y:.3f}dB" for y in y_vals]
        for rect, label in zip(rects, labels):
            height = rect.get_height()
            ax[colidx].text(
                rect.get_x() + rect.get_width() / 2, height + y_min - 0.1, label, ha="center", va="top", color="w"
            )

        # label deltas
        if "diff_to_prev_proc_step_dB" in subdf_p:
            labels = [f"{y*1e3:+.0f}mdB" for y in subdf_p["diff_to_prev_proc_step_dB"]]
            for idx in range(1, len(labels)):
                y_start = rects[idx - 1].get_height() + y_min
                y_end = rects[idx].get_height() + y_min
                x_start = rects[idx - 1].get_x() + rects[idx - 1].get_width() / 2
                x_end = rects[idx].get_x() + rects[idx].get_width() / 2

                ax[colidx].text(x=(x_start + x_end) / 2, y=max(y_start, y_end), s=labels[idx], ha="center", va="bottom")

        if not is_referenced:
            unref_warning = AnchoredText("unreferenced data!", loc="upper center", prop={"color": "r"})
            ax[colidx].add_artist(unref_warning)

    ax[0].set_ylabel("single facet transmission [dB]")

    fig.tight_layout()

    #
    # supplementary plot: overimposed spectra
    #

    fig_spectra, ax = plt.subplots(nrows=1, ncols=1, figsize=(12, 4.8))

    for measid in output_df["measurement_id"].unique():

        df = raw_dfs[measid]

        meas_info = output_df.loc[output_df["measurement_id"] == measid].iloc[0]

        ax.plot(
            df["wavelength_m"] * 1e9,
            df["optical_power_dBm"],
            label=meas_info["opt_path_name"] + " at " + meas_info["packaging_step"],
        )

        if not is_referenced:
            unref_warning = AnchoredText("unreferenced data!", loc="upper right", prop={"color": "r"})
            ax.add_artist(unref_warning)
            ax.set_ylabel("received optial power [dBm]")
        else:
            ax.set_ylabel("fiber-to-fiber transmission [dB]")

    ax.set_xlabel("wavelength [nm]")
    ax.legend(title="optical paths at packaging step", bbox_to_anchor=(1.0, 1.0))
    ax.set_title(f'Overimposed Spectra for Run #{global_meta["run_id"]} of {global_meta["build_workflow_step_name"]}') # noqa
    fig_spectra.tight_layout()

    #
    # assemble output
    #

    return AnalysisFunctionOutput(
        output=global_outputs,
        meta=global_meta,
        summary_plot=matplotlib_fig_to_png(fig),
        supplementary_plots={"overimposed spectra": matplotlib_fig_to_png(fig_spectra)},
        run_id=run_id,
    )
