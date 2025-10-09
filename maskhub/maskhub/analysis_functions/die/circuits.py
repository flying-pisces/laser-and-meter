import numpy as np
from maskhub import models
import matplotlib.pyplot as plt
from maskhub.analysis_functions.utils.tree import (
    get_loss_tree,
    loss_tree_to_icicle,
    AdditionTree,
)
from maskhub.analysis_functions.utils.queries import analysis_query, die_query
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from typing import Optional
from sqlalchemy import String
import plotly.graph_objects as go
import plotly.io as pio
import xarray as xr
from dataclasses import asdict
import json
import copy


def circuit_loss(
    die_id: int, circuit_id: int | None = None, norm_1sigma_mean_threshold: float = 2
):
    """Loss function for any circuit.

    Args:
        die_id: The die id to trigger the circuit analysis
        circuit_id: The circuit id to trigger the circuit analysis.

    Notes:
        The structure of `loss_params` in a given circuit is as follows:
        :code:`circuits.meta`: ::

            # test_map : how to grab the data
            # component_tree (optional): how to split up the contributions
            # component_path_breakdown : contribution of each component in the path
            # keys: the different paths for the loss calculation
            circuit.meta = {
                "loss_params": {
                    "keys":[
                        "key1",
                        "key2",
                        ...
                    ],
                    "component_tree":{
                        "key1":{
                            'category1': {
                                'elem1': null,
                                'elem2': null
                                ...
                            },
                            'category2': {
                                'category2.1': {...},
                                ...
                            }
                        },
                        ...
                    },
                    "component_path_breakdown":{
                        "key1":{
                            "elem1": #,
                            "elem2": #,
                            ...
                        },
                        ...
                    },
                    "test_map":{   # different arguments that may be passed
                        "passive_on_die":{
                            "device_group_name":"...",
                            "factor": 1e-3
                            "run_id": ...    # optional (but recommended!), otherwise latest run!
                        },
                        "passive_off_die":{
                            "proxy_wafer_name":"...",  # wafer to grab data from if off-die
                            "device_group_name":"...",
                            "factor": 1e-3
                        },
                        "bto_phase_shifter":{
                            "factor": 1e-4,
                            "loss_type":"fdl",
                            "device_group_name":"...",
                            "fdl_voltage":15
                        },
                    }
                }
            }

    Raises:
        ValueError: If the loss params dictionary in the circuit meta field isn't present or formatted correctly

    Returns:
        :code:`output`: ::

            {
                'circuit_name': str                     # Name of the circuit to get the loss
                'loss': float | list[float],            # Total loss in the circuit for each key
                'loss_var': float | list[float],        # Total loss variance in the circuit for each key
                'loss_tree': str (json),                # Loss component full tree
                'loss_var_tree': str (json),            # Loss variance component full tree
                'loss_breakdown': str (json),           # Loss tree by leaf component breakdown
                'loss_var_breakdown': str (json),       # Loss variance tree by leaf component breakdown
                'keys': list[str],                      # Path labels for which to calculate a separate loss tree
                                                        # if not specified, assumes a balanced netlist (like hadamard)
            }

        :code:`meta`: ::

            {
                'analysis_ids': list[int],    # List of analysis IDs accessed by this function.
                'measurement_ids': list[int], # List of measurement IDs associated w/ analysis IDs above.
            }
    """
    # circuit
    circuit: models.Circuit = models.Circuit.query.filter(
        models.Circuit.id == circuit_id
    ).one()
    if "loss_params" not in circuit.meta:
        raise ValueError("Could not find loss_params in the circuit metadata.")
    loss_params = circuit.meta["loss_params"]
    return _circuit_loss(die_id, loss_params, circuit.name, norm_1sigma_mean_threshold)


def _circuit_loss(
    die_id: int, loss_params: dict, circuit_name: str, norm_1sigma_mean_threshold: float
):
    # component to path breakdown stored for the circuit
    component_path_breakdown = loss_params["component_path_breakdown"]
    # component tree stored in the circuit, or get the component path breakdown by default
    default_component_trees = {
        key: {elem: None for elem in component_path_breakdown[key]}
        for key in component_path_breakdown
    }
    component_trees = loss_params.get("component_tree", default_component_trees)
    # component to test structure map for the queries
    test_map = loss_params["test_map"]
    # keys
    keys = loss_params.get("keys", list(loss_params["component_path_breakdown"].keys()))

    elem_loss, elem_var = {}, {}
    analyses = []

    cached_results = {}

    for elem_name, element in test_map.items():
        if elem_name not in test_map:
            raise ValueError(
                "Could not find the element name in the test map to retrieve data."
            )

        if "loss" in element:
            if "loss_var" in element:
                analysis = []
                loss, var = element["loss"], element["loss_var"]
            else:
                loss, var = element["loss"], 0

        device_group_name = element.get(
            "device_group_name", element.get("proxy_device_group_name")
        )
        if device_group_name is None and not element.get("loss_type") == "constant":
            raise ValueError(
                "`device_group_name` or `proxy` must be specified to attach MH data."
            )
        elem_tuple = (
            device_group_name,
            die_id,
            element.get("proxy_wafer_name"),
            element.get("nearest_neighbor", True),
            element.get("exclude_die_ids", ()),
            element.get("run_id"),
        )
        if element.get("loss_type") == "fdl":
            if elem_tuple not in cached_results:
                analysis, voltage_and_loss = _get_fdl_from_die(*elem_tuple)
                cached_results[elem_tuple] = (analysis, voltage_and_loss)
            else:
                analysis, voltage_and_loss = cached_results[elem_tuple]
            fdl = [
                loss[v.index(element["fdl_voltage"])] for v, loss in voltage_and_loss
            ]
            loss = float(np.nanmean(fdl))
            var = float(np.nanstd(fdl) ** 2)
        elif element.get("loss_type") == "constant":
            analysis = None
            loss = element.get("loss", 0)
            var = element.get("loss_var", 0)
        else:
            if elem_tuple not in cached_results:
                analysis, loss, var = _get_loss_from_die(
                    *elem_tuple,
                    function_type=element.get("loss_type", "loss"),
                    norm_1sigma_mean_threshold=norm_1sigma_mean_threshold,
                )
                cached_results[elem_tuple] = (analysis, loss, var)
            else:
                analysis, loss, var = cached_results[elem_tuple]

        if analysis:
            analyses.extend(analysis)
        elem_loss[elem_name] = loss * element.get("factor", 1)
        elem_var[elem_name] = var * element.get("factor", 1)

    def recursive_loss_tree(
        _loss_tree, _loss_var_tree, component_tree, key, used_elems: list
    ):
        for elem in component_tree:
            if component_tree[elem] is None:
                if elem in component_path_breakdown[key]:
                    loss = elem_loss[elem] * component_path_breakdown[key][elem]
                    var = elem_var[elem] * component_path_breakdown[key][elem]
                    _loss_tree[elem], _loss_var_tree[elem] = loss, var
                    used_elems.append(elem)
                else:
                    del _loss_tree[elem]
                    del _loss_var_tree[elem]
            else:
                _loss_tree[elem], _loss_var_tree[elem] = recursive_loss_tree(
                    _loss_tree[elem],
                    _loss_var_tree[elem],
                    component_tree[elem],
                    key,
                    used_elems,
                )
        return _loss_tree, _loss_var_tree

    loss_tree, loss_var_tree = {}, {}
    loss, loss_var = {}, {}
    for key in keys:
        used_elems = []
        loss_tree[key], loss_var_tree[key] = recursive_loss_tree(
            copy.deepcopy(component_trees[key]),
            copy.deepcopy(component_trees[key]),
            component_trees[key],
            key,
            used_elems,
        )
        unused_elems = set(component_path_breakdown[key].keys()) - set(used_elems)
        if unused_elems:
            loss_tree[key]["other"] = {
                elem: elem_loss[elem] * component_path_breakdown[key][elem]
                for elem in unused_elems
            }
            loss_var_tree[key]["other"] = {
                elem: elem_var[elem] * component_path_breakdown[key][elem]
                for elem in unused_elems
            }
        loss_tree[key] = get_loss_tree(key, loss_tree[key])
        loss_var_tree[key] = get_loss_tree(key, loss_var_tree[key])
        loss[key], loss_var[key] = recursive_loss_tree(
            copy.deepcopy(default_component_trees[key]),
            copy.deepcopy(default_component_trees[key]),
            default_component_trees[key],
            key,
            [],
        )
        loss[key] = get_loss_tree(key, loss[key])
        loss_var[key] = get_loss_tree(key, loss_var[key])

    if len(keys) == 1:
        key = keys[0]
        output = {
            "circuit_name": circuit_name,
            "loss_tree": loss_tree[key].flat_dict(),
            "loss_var_tree": loss_var_tree[key].flat_dict(),
            "loss_breakdown": loss[key].flat_dict(),
            "loss_var_breakdown": loss_var[key].flat_dict(),
            "loss": loss[key].total,
            "loss_var": loss_var[key].total,
            "keys": keys,
        }
        summary_plot = matplotlib_fig_to_png(
            _loss_split_plot(loss_tree[key], key, output["loss"])
        )
    else:
        output = {
            "circuit_name": circuit_name,
            "loss_tree": {},
            "loss_var_tree": {},
            "loss_breakdown": {},
            "loss_var_breakdown": {},
            "loss": {},
            "loss_var": {},
            "keys": keys,
        }
        for key in keys:
            output["loss_tree"] |= loss_tree[key].flat_dict()
            output["loss_var_tree"] |= loss_var_tree[key].flat_dict()
            output["loss_breakdown"] |= loss[key].flat_dict()
            output["loss_var_breakdown"] |= loss_var[key].flat_dict()
            output["loss"] |= {f"{key}": loss[key].total}
            output["loss_var"] |= {f"{key}": loss_var[key].total}
        summary_plot = matplotlib_fig_to_png(_loss_key_plot(loss_tree))

    def _all_split_plot(tree: AdditionTree, branch, cur_plots=None):
        cur_plots = {} if cur_plots is None else cur_plots
        for subtree in tree.subtrees:
            cur_plots = _all_split_plot(subtree, f"{branch}.{subtree.label}", cur_plots)
        if tree.subtrees:
            cur_plots[branch] = matplotlib_fig_to_png(
                _loss_split_plot(tree, branch, tree.total)
            )
        return cur_plots

    supplementary_plots = {}
    for key in keys:
        supplementary_plots |= _all_split_plot(loss_tree[key], key)

    return AnalysisFunctionOutput(
        die_id=die_id,
        output=output,
        meta={"analysis_ids": [a.id for a in analyses]},
        summary_plot=summary_plot,
        supplementary_plots=supplementary_plots,
    )


def hadamard_loss(
    die_id: int,
    num_ports_list: tuple[int, ...] = (4, 8, 16, 32, 64),
    coupler_loss_device_group_id: Optional[str] = None,
    crossing_loss_device_group_id: Optional[str] = None,
    waveguide_um_loss_device_group_id: Optional[str] = None,
    coupler_loss_wafer_id: Optional[int] = None,
    crossing_loss_wafer_id: Optional[int] = None,
    waveguide_um_loss_wafer_id: Optional[int] = None,
    local_average: bool = True,
    constant_loss_per_stage: float = 0,
    total_pitch_adjuster_length_um: float = 0,
    coupler_loss_db: Optional[float] = None,
    crossing_loss_db: Optional[float] = None,
    waveguide_um_loss_db: Optional[float] = None,
    ler_bend_factor: float = 1.25,
    element_loss_factor_db: float = 1e-3,
    wg_loss_factor_db: float = 1e-6,
    num_ports_out: float | None = None,
):
    """Hadamard loss function for validation and screening at signal wavelength.

    Args:
        die_id: The die ID containing the Hadamard circuit.
        num_ports_list: Number of IO in the Hadamard.
        coupler_loss_device_group_id: Coupler device group for the
            loss cutback in Hadamard calc. Defaults to None.
        crossing_loss_device_group_id: Crossing device group for the
            loss cutback in Hadamard calc. Defaults to None.
        waveguide_um_loss_device_group_id: Waveguide device group for
            the loss cutback in Hadamard calc. Defaults to None.
        total_pitch_adjuster_length_um: Total pitch adjuster length in the Hadamard. Defaults to 0.
        coupler_loss_wafer_id: Wafer ID for alternative coupler
            cutback if there is no structure on die. Defaults to None.
        crossing_loss_wafer_id: Wafer ID for alternative
            crossing cutback if there is no structure on die. Defaults to None.
        waveguide_um_loss_wafer_id: Wafer ID for alternative
            waveguide cutback if there is no structure on die. Defaults to None.
        local_average: Whether to do local die averaging for die
            screening (average nearest neighbors). Defaults to True.
        constant_loss_per_stage: Constant loss contribution
            per stage in the Hadamard. Defaults to 0.
        coupler_loss_db: If not None, override coupler
            loss with manual input in dB. Defaults to None.
        crossing_loss_db: If not None, override crossing
            loss with manual input in dB. Defaults to None.
        waveguide_um_loss_db: If not None, override waveguide
            loss (in um) with manual input in dB. Defaults to None.
        ler_bend_factor: LER bend factor to multiply and
            calculate worst-case waveguide loss. Defaults to 1.25.
        element_loss_factor_db: Element loss factor (unit conversion to dB). Defaults to 1e-3.
        wg_loss_factor_db: Waveguide loss factor (unit conversion to dB / um). Defaults to 1e-6.

    Returns:
        The Analysis output for Hadamard loss function screening at signal wavelength.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`output`: ::

            {
                'total_loss': float,                # Total loss in the Hadamard
                # The loss tree (coupler, crossing, per-stage loss, routing).
                'loss_tree': str (json string),
            }

        :code:`meta`: ::

            {
                # List of analysis IDs accessed by this function.
                'analysis_ids': list[int],
                # List of measurement IDs associated w/ analysis IDs above.
                'measurement_ids': list[int],
            }

    Owner:
        Sunil Pai (spai@psiquantum.com)
    """

    analyses = []
    coupler_var, crossing_var, waveguide_um_var = 0, 0, 0
    if coupler_loss_db is None:
        coupler_analyses, coupler_loss_db, coupler_var = _get_loss_from_die(
            coupler_loss_device_group_id, die_id, coupler_loss_wafer_id, local_average
        )
        analyses += coupler_analyses
        coupler_loss_db *= element_loss_factor_db
        coupler_var *= element_loss_factor_db**2
    if crossing_loss_db is None:
        crossing_analyses, crossing_loss_db, crossing_var = _get_loss_from_die(
            crossing_loss_device_group_id, die_id, crossing_loss_wafer_id, local_average
        )
        analyses += crossing_analyses
        crossing_loss_db *= element_loss_factor_db
        crossing_var *= element_loss_factor_db**2
    if waveguide_um_loss_db is None:
        waveguide_um_analyses, waveguide_um_loss_db, waveguide_um_var = (
            _get_loss_from_die(
                waveguide_um_loss_device_group_id,
                die_id,
                waveguide_um_loss_wafer_id,
                local_average,
            )
        )
        analyses += waveguide_um_analyses
        waveguide_um_loss_db *= wg_loss_factor_db
        waveguide_um_var *= wg_loss_factor_db**2

    tree = _hadamard_loss_tree(
        np.array(num_ports_list),
        coupler_loss_db,
        crossing_loss_db,
        waveguide_um_loss_db,
        constant_loss_per_stage,
        total_pitch_adjuster_length_um,
        ler_bend_factor,
        num_ports_out,
    )

    var_tree = _hadamard_loss_tree(
        np.array(num_ports_list),
        coupler_var,
        crossing_var,
        waveguide_um_var,
        constant_loss_per_stage,
        total_pitch_adjuster_length_um,
        ler_bend_factor,
        num_ports_out,
    )

    loss_tree = get_loss_tree("hadamard", tree)
    loss_var_tree = get_loss_tree("hadamard_var", var_tree)
    output = {
        "total_loss": loss_tree.total.tolist(),
        "total_loss_var": loss_var_tree.total.tolist(),
        "loss_tree": json.dumps(asdict(loss_tree.listify)),
        "loss_var_tree": json.dumps(asdict(loss_var_tree.listify)),
        "waveguide_um_loss_db": waveguide_um_loss_db,
        "crossing_loss_db": crossing_loss_db,
        "coupler_loss_db": coupler_loss_db,
        "waveguide_um_loss_var": waveguide_um_var,
        "crossing_loss_var": crossing_var,
        "coupler_loss_var": coupler_var,
        "num_ports_list": list(num_ports_list),
    }
    return AnalysisFunctionOutput(
        die_id=die_id,
        output=output,
        meta={"analysis_ids": [a.id for a in analyses]},
        summary_plot=matplotlib_fig_to_png(
            _loss_split_plot(
                tree,
                "Hadamard",
                loss_tree.total,
                np.array(num_ports_list),
                "Num ports (N)",
                logx=True,
            )
        ),
        supplementary_plots={
            "hadamard_variance": matplotlib_fig_to_png(
                _loss_split_plot(
                    loss_var_tree,
                    "Hadamard variance",
                    loss_var_tree.total,
                    np.array(num_ports_list),
                    "Num ports (N)",
                    logx=True,
                )
            )
        },
    )


def bto_phase_shifter_loss(
    die_id: int,
    field_dependent_loss_device_group_id: Optional[str] = None,
    elevator_loss_device_group_id: Optional[str] = None,
    waveguide_um_loss_device_group_id: Optional[str] = None,
    field_dependent_loss_wafer_id: Optional[int] = None,
    elevator_loss_wafer_id: Optional[int] = None,
    waveguide_um_loss_wafer_id: Optional[int] = None,
    local_average: bool = True,
    total_routing_length_um: float = 0,
    phase_shifter_length_cm: float = 0,
    field_dependent_voltage_V: Optional[float] = None,
    field_dependent_loss_db: Optional[float] = None,
    elevator_loss_db: Optional[float] = None,
    waveguide_um_loss_db: Optional[float] = None,
    ler_bend_factor: float = 1.25,
    element_loss_factor_db: float = 1e-3,
    wg_loss_factor_db: float = 1e-6,
):
    """BTO phase shifter loss function

    Args:
        die_id: The die ID containing the Hadamard circuit.
        field_dependent_loss_device_group_id: Field dependent loss device group
            for the loss cutback in phase shifter calc. Defaults to None.
        elevator_loss_device_group_id: Elevator device group for the
            loss cutback in Hadamard calc. Defaults to None.
        waveguide_um_loss_device_group_id: Waveguide device group for the
            loss cutback in Hadamard calc. Defaults to None.
        field_dependent_loss_wafer_id: Wafer ID for alternative FDL cutback
            if there is no structure on die. Defaults to None.
        elevator_loss_wafer_id: Wafer ID for alternative elevator cutback
            if there is no structure on die. Defaults to None.
        waveguide_um_loss_wafer_id: Wafer ID for waveguide cutback
            if there is no structure on die. Defaults to None.
        local_average: Local die averaging. Defaults to True.
        total_routing_length_um: Total routing length for the cell. Defaults to 0.
        phase_shifter_length_cm: Phase shifter length in cm. Defaults to 0.
        field_dependent_voltage_V: Voltage(s) for the field dependent loss(es). Defaults to None.
        field_dependent_loss_db: Field dependent loss(es). Defaults to None.
        elevator_loss_db: Elevator loss for the phase shifter. Defaults to None.
        waveguide_um_loss_db: Waveguide loss in microns. Defaults to None.
        ler_bend_factor: LER bend factor. Defaults to 1.25.
        element_loss_factor_db: Element loss factor in dB. Defaults to 1e-3.
        wg_loss_factor_db: Waveguide loss factor in dB. Defaults to 1e-6.

    Returns:
        The Analysis output for BTO phase shifter loss function screening at signal wavelength.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`output`: ::

            {
                'total_loss': float,        # Total loss in the BTO switch
                'loss_tree': str (json),    # Labels for each node in the loss tree (elevator, bto silicon nitride).
                'voltages': list[float],    # Voltages for the phase shifter for which loss is evaluated.
            }

        :code:`meta`: ::

            {
                'analysis_ids': list[int],    # List of analysis IDs accessed by this function.
                'measurement_ids': list[int], # List of measurement IDs associated w/ analysis IDs above.
            }

    Owner:
        Sunil Pai (spai@psiquantum.com)
    """

    analyses = []

    elevator_var, waveguide_um_var, field_dependent_loss_var = 0, 0, 0
    if field_dependent_loss_db is None:
        fdl_analyses, voltage_and_loss = _get_fdl_from_die(
            field_dependent_loss_device_group_id,
            die_id,
            field_dependent_loss_wafer_id,
            local_average,
        )
        analyses += fdl_analyses

        fdl = xr.concat(
            [xr.DataArray(loss, coords={"voltage": v}) for v, loss in voltage_and_loss],
            "analysis",
        )

        field_dependent_loss_db = fdl.mean("analysis", skipna=True).data
        field_dependent_loss_var = fdl.std("analysis", skipna=True).data ** 2
        field_dependent_voltage_V = fdl["voltage"].data

    voltages = np.array(field_dependent_voltage_V)

    if elevator_loss_db is None:
        elevator_analyses, elevator_loss_db, elevator_var = _get_loss_from_die(
            elevator_loss_device_group_id, die_id, elevator_loss_wafer_id, local_average
        )
        analyses += elevator_analyses
        elevator_loss_db *= element_loss_factor_db
        elevator_var *= element_loss_factor_db**2

    if waveguide_um_loss_db is None:
        waveguide_um_analyses, waveguide_um_loss_db, waveguide_um_var = (
            _get_loss_from_die(
                waveguide_um_loss_device_group_id,
                die_id,
                waveguide_um_loss_wafer_id,
                local_average,
            )
        )
        analyses += waveguide_um_analyses
        waveguide_um_loss_db *= wg_loss_factor_db
        waveguide_um_var *= wg_loss_factor_db**2

    tree = _phase_shifter_loss_tree(
        elevator_loss_db,
        field_dependent_loss_db,
        phase_shifter_length_cm,
        waveguide_um_loss_db,
        total_routing_length_um,
        ler_bend_factor,
    )
    var_tree = _phase_shifter_loss_tree(
        elevator_var,
        field_dependent_loss_var,
        phase_shifter_length_cm,
        waveguide_um_var,
        total_routing_length_um,
        ler_bend_factor,
    )
    _loss_tree = get_loss_tree("switch", tree)
    _var_tree = get_loss_tree("switch", var_tree)
    output = {
        "total_loss": (
            _loss_tree.total
            if np.isscalar(_loss_tree.total)
            else _loss_tree.total.tolist()
        ),
        "total_loss_var": (
            _var_tree.total
            if np.isscalar(_var_tree.total)
            else _var_tree.total.tolist()
        ),
        "loss_tree": json.dumps(asdict(_loss_tree.listify)),
        "loss_var_tree": json.dumps(asdict(_var_tree.listify)),
        "elevator_loss_db": elevator_loss_db,
        "field_dependent_loss_db": field_dependent_loss_db.tolist(),
        "waveguide_um_loss_db": waveguide_um_loss_db,
        "elevator_loss_var": elevator_var,
        "field_dependent_loss_var": field_dependent_loss_var.tolist(),
        "waveguide_um_loss_var": waveguide_um_var,
        "voltages": voltages.tolist(),
    }

    return AnalysisFunctionOutput(
        die_id=die_id,
        output=output,
        meta={"analysis_ids": [a.id for a in analyses]},
        summary_plot=matplotlib_fig_to_png(
            _loss_split_plot(tree, "BTO", _loss_tree.total, voltages, "Voltage (V)")
        ),
    )


def mux_loss_single_die(
    die_id: int,
    num_ports_in: int = 64,
    num_ports_out: int = 64,
    fiber_to_chip_loss_db: float = 0,
    fiber_to_chip_loss_std_db: float = 0,
    input_route_length_um: float = 0,
    output_route_length_um: float = 0,
    hadamard_to_switch_length_um: float = 0,
    summary_plot_bias_voltage_V: float = 15,
):
    """Single die MUX loss function (for CH* tapeouts PoC).

    Args:
        die_id: Die ID for the MUX.
        num_ports_in: Number of input ports. Defaults to 64.
        num_ports_out: Number of output ports. Defaults to 64.
        fiber_to_chip_loss_db: Contribution from fiber to chip loss. Defaults to 0.
        input_route_length_um: Input routing length for the input hadamard. Defaults to 0.
        output_route_length_um: Output routing length for the output hadamard. Defaults to 0.
        hadamard_to_switch_length_um: Cumulative length of the routing before and after the switches. Defaults to 0.
        summary_plot_bias_voltage_V: The bias voltage for the summary plot
            (ignored until we get the plotly thing to work!). Defaults to 15 (V).

    Raises:
        ValueError: If cannot find the die analysis for the different subcircuits of the MUX.

    Returns:
        The Analysis output for MUX loss function at signal wavelength.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`output`: ::

            {
                'total_loss': float,        # Total loss in the MUX
                # Labels for each node in the loss tree (switch, hadamards, connections).
                'loss_tree': str (json),
                # Voltages for the phase shifter for which loss is evaluated.
                'voltages': list[float],
            }

        :code:`meta`: ::

            {
                # List of analysis IDs accessed by this function.
                'analysis_ids': list[int],
                # List of measurement IDs associated w/ analysis IDs above.
                'measurement_ids': list[int],
            }

    Owner:
        Sunil Pai (spai@psiquantum.com)
    """

    hadamard_in: models.Analysis = (
        analysis_query(function_name="hadamard_loss", trigger_model="die")
        .filter(models.Die.id == die_id)
        .filter(models.Analysis.is_latest.is_(True))
        .order_by(models.Analysis.id.desc())
        .first()
    )
    if hadamard_in is None:
        raise ValueError(
            f"Could not find hadamard{num_ports_in} loss analysis for die {die_id}"
        )

    hadamard_out: models.Analysis = (
        hadamard_in
        if num_ports_in == num_ports_out
        else analysis_query(function_name="hadamard_loss", trigger_model="die")
        .filter(models.Die.id == die_id)
        .filter(models.Analysis.is_latest.is_(True))
        .order_by(models.Analysis.id.desc())
        .first()
    )
    if hadamard_out is None:
        raise ValueError(
            f"Could not find hadamard{num_ports_out} loss analysis for die {die_id}"
        )

    switch: models.Analysis = (
        analysis_query(function_name="bto_phase_shifter_loss", trigger_model="die")
        .filter(models.Die.id == die_id)
        .filter(models.Analysis.is_latest.is_(True))
        .order_by(models.Analysis.id.desc())
        .first()
    )
    if switch is None:
        raise ValueError(f"Could not find bto phase shifter analysis for die {die_id}")

    waveguide_um_loss_db = hadamard_out.parameters["waveguide_um_loss_db"]

    if waveguide_um_loss_db is None:
        waveguide_um_loss_device_group_id = hadamard_in.parameters[
            "waveguide_um_loss_device_group_id"
        ]
        waveguide_um_loss_wafer_id = hadamard_in.parameters[
            "waveguide_um_loss_wafer_id"
        ]
        wg_loss_factor_db = hadamard_in.parameters["wg_loss_factor_db"]
        local_average = hadamard_in.parameters["local_average"]
        _, waveguide_um_loss_db, waveguide_um_loss_var = _get_loss_from_die(
            waveguide_um_loss_device_group_id,
            die_id,
            waveguide_um_loss_wafer_id,
            local_average,
        )
        waveguide_um_loss_db *= wg_loss_factor_db
        waveguide_um_loss_var *= wg_loss_factor_db**2

    num_ports_in_index = hadamard_in.output["num_ports_list"].index(num_ports_in)
    num_ports_out_index = hadamard_in.output["num_ports_list"].index(num_ports_out)

    tree: AdditionTree = AdditionTree.combine_trees(
        "mux",
        [
            AdditionTree.from_json_str(hadamard_in.output["loss_tree"])
            .relabel("hadamard_in")
            .select_index(num_ports_in_index),
            AdditionTree.from_json_str(hadamard_out.output["loss_tree"])
            .relabel("hadamard_out")
            .select_index(num_ports_out_index),
            AdditionTree.from_json_str(switch.output["loss_tree"]),
            get_loss_tree(
                "connections",
                {
                    "interconnects": {"fiber_to_chip": 2 * fiber_to_chip_loss_db},
                    "routing": {
                        "input": waveguide_um_loss_db * input_route_length_um,
                        "output": waveguide_um_loss_db * output_route_length_um,
                        "hadamard_to_switch": waveguide_um_loss_db
                        * hadamard_to_switch_length_um,
                    },
                },
            ),
        ],
    )

    var_tree: AdditionTree = AdditionTree.combine_trees(
        "mux_var",
        [
            AdditionTree.from_json_str(hadamard_in.output["loss_var_tree"])
            .relabel("hadamard_in")
            .select_index(num_ports_in_index),
            AdditionTree.from_json_str(hadamard_out.output["loss_var_tree"])
            .relabel("hadamard_out")
            .select_index(num_ports_out_index),
            AdditionTree.from_json_str(switch.output["loss_var_tree"]),
            get_loss_tree(
                "connections",
                {
                    "interconnects": {
                        "fiber_to_chip": 2 * fiber_to_chip_loss_std_db**2
                    },
                    "routing": {
                        "input": waveguide_um_loss_var * input_route_length_um,
                        "output": waveguide_um_loss_var * output_route_length_um,
                        "hadamard_to_switch": waveguide_um_loss_var
                        * hadamard_to_switch_length_um,
                    },
                },
            ),
        ],
    )

    voltages = switch.output["voltages"]
    # TODO: when plotly enabled, use this to select and index in the tree and just plot that icicle plot
    # bias_idx = int(np.argmin(np.abs(np.array(voltages) - summary_plot_bias_voltage_V)))

    aid = "analysis_ids"

    return AnalysisFunctionOutput(
        die_id=die_id,
        output={
            "total_loss": (
                tree.total if np.isscalar(tree.total) else tree.total.tolist()
            ),
            "loss_tree": json.dumps(asdict(tree.listify)),
            "loss_var_tree": json.dumps(asdict(var_tree.listify)),
            "voltages": voltages,
        },
        meta={
            "analysis_ids": hadamard_in.meta[aid]
            + hadamard_out.meta[aid]
            + switch.meta[aid]
        },
        summary_plot=matplotlib_fig_to_png(
            _loss_split_plot(tree, "MUX", tree.total, voltages, "Voltage (V)")
        ),  # TODO: change to _icicle_plot(tree.select_index(bias_idx))
        supplementary_plots={
            "mux": matplotlib_fig_to_png(
                _loss_split_plot(tree, "MUX", tree.total, voltages, "Voltage (V)")
            ),
            "switch": matplotlib_fig_to_png(
                _loss_split_plot(
                    tree.st_dict["switch"],
                    "BTO switch",
                    tree.st_dict["switch"].total,
                    voltages,
                    "Voltage (V)",
                )
            ),
            "connections": matplotlib_fig_to_png(
                _loss_split_plot(
                    tree.st_dict["connections"],
                    "Fiber-to-chip",
                    tree.st_dict["connections"].total,
                )
            ),
            "hadamard_in": matplotlib_fig_to_png(
                _loss_split_plot(
                    tree.st_dict["hadamard_in"],
                    "Hadamard",
                    tree.st_dict["hadamard_in"].total,
                )
            ),
            "hadamard_out": matplotlib_fig_to_png(
                _loss_split_plot(
                    tree.st_dict["hadamard_out"],
                    "Hadamard",
                    tree.st_dict["hadamard_out"].total,
                )
            ),
        },
    )


def _hadamard_loss_tree(
    n: int,
    coupler: float,
    crossing: float,
    waveguide_um: float,
    per_stage: float = 0,
    total_pitch_adjuster_length_um: float = 0,
    ler_bend_factor: float = 1.25,
    n_out: int = None,
):
    eff_n = n if n_out is None else min(n, n_out)

    coupler_loss = coupler * np.log2(n)
    crossing_loss = crossing * (eff_n - np.log2(eff_n) - 1)
    stage_loss = per_stage * (np.log2(eff_n) - 1)
    pitch_adjuster = total_pitch_adjuster_length_um * waveguide_um * ler_bend_factor
    return {
        "crossing": crossing_loss,
        "routing": pitch_adjuster,
        "stage": stage_loss,
        "coupler": coupler_loss,
    }


def _phase_shifter_loss_tree(
    elevator: float,
    lpcm_db: float,
    length_cm: float,
    waveguide_um: float,
    total_routing_length_um: float = 0,
    ler_bend_factor: float = 1.25,
):
    return {
        "elevator": elevator * 2,
        "bto_sin": lpcm_db * length_cm,
        "routing": waveguide_um * total_routing_length_um * ler_bend_factor,
    }


def _get_analyses_from_die(
    function_name: str,
    device_group_id: str,
    die_id: int,
    wafer_id: int,
    nearest_neighbor: bool,
    run_id: int = None,
):
    die = die_query(die_id).one()
    query = models.Die.query.join(models.Wafer).filter(models.Wafer.id == die.wafer.id)
    die_ids = (
        [
            d.id
            for d in query.filter(
                (die.x - nearest_neighbor <= models.Die.x)
                & (models.Die.x <= die.x + nearest_neighbor)
                & (die.y - nearest_neighbor <= models.Die.y)
                & (models.Die.y <= die.y + nearest_neighbor)
            ).all()
        ]
        if nearest_neighbor
        else [die.id]
    )
    a_query = (
        analysis_query(function_name=function_name, trigger_model="die")
        .filter(models.Die.id.in_(die_ids))
        .filter(
            models.Analysis.parameters["device_group_id"].astext.cast(String)
            == device_group_id
        )
        .filter(models.Analysis.is_latest.is_(True))
        .filter(models.Analysis.is_bad.is_(False))
    )

    analyses = (
        a_query.all()
        if not run_id
        else a_query.filter(models.Analysis.parameters["run_id"] == run_id).all()
    )

    if len(analyses) == 0:
        analyses = (
            analysis_query(function_name=function_name, trigger_model="die")
            .join(models.Wafer, models.Wafer.id == models.Die.wafer_id)
            .filter(models.Wafer.name == wafer_id)
            .filter(
                models.Analysis.parameters["device_group_id"].astext.cast(String)
                == device_group_id
            )
            .filter(models.Analysis.is_latest.is_(True))
            .all()
        )
        if len(analyses) == 0:
            raise ValueError(
                f"Could not find any analyses to calculate the average loss.\n"
                f"device_group: {device_group_id}, die_id: {die_id}, wafer_id: {wafer_id}, run_id: {run_id}."
            )
    return analyses


def _check_loss_output(
    output, norm_1sigma_mean: float = 1, backup_cutback_r2_mean_threshold: float = 0.9
):
    if "norm_1sigma_mean" in output:
        return output["norm_1sigma_mean"] < norm_1sigma_mean
    else:
        return output["cutback_r2_mean"] > backup_cutback_r2_mean_threshold


def _get_loss_from_die(
    device_group_id: str,
    die_id: int,
    wafer_id: int,
    nearest_neighbor: bool,
    exclude_die_ids: list | set = None,
    run_id: int = None,
    function_type: str = "loss",
    norm_1sigma_mean_threshold: float = 1,
):
    exclude_die_ids = [] if exclude_die_ids is None else exclude_die_ids
    found_dies = False
    function_name = {
        "loss": "loss_cutback",
        "pump": "loss_cutback",
        "ring": "ring_loss_cutback",
        "pump_ring": "ring_loss_cutback",
    }[function_type]
    value_name = {
        "loss": "signal_value",
        "ring": "signal_loss",
        "pump": "center_value",
        "pump_ring": "center_loss",
    }[function_type]
    while not found_dies:
        analyses = _get_analyses_from_die(
            function_name, device_group_id, die_id, wafer_id, nearest_neighbor, run_id
        )
        if function_name == "loss_cutback":
            analyses = [
                a
                for a in analyses
                if _check_loss_output(a.output, norm_1sigma_mean_threshold)
                and (not nearest_neighbor or (a.output["cutback_r2_mean"] < 1))
                and (np.mean(a.output[value_name]) > 0)
                and (a.die_id not in exclude_die_ids)
            ]
        else:
            analyses = [
                a
                for a in analyses
                if (a.output[value_name] > 0) and (a.die_id not in exclude_die_ids)
            ]
        mean_losses = [np.mean(a.output[value_name]) for a in analyses]
        if len(mean_losses) > 0:
            found_dies = True
        else:
            if nearest_neighbor > 5:
                raise ValueError(
                    f"Could not find any analyses to calculate the average loss.\n"
                    f"device_group: {device_group_id}, die_id: {die_id}, wafer_id: {wafer_id}, run_id: {run_id}."
                )
            nearest_neighbor += 1
    return analyses, np.nanmean(mean_losses), np.nanstd(mean_losses) ** 2


def _get_fdl_from_die(
    device_group_id: str,
    die_id: int,
    wafer_id: int,
    nearest_neighbor: bool,
    exclude_die_ids: list | set = None,
    run_id: int = None,
):
    exclude_die_ids = [] if exclude_die_ids is None else exclude_die_ids
    analyses = _get_analyses_from_die(
        "field_dependent_loss_cutback",
        device_group_id,
        die_id,
        wafer_id,
        nearest_neighbor,
        run_id,
    )
    analyses = [
        a
        for a in analyses
        if np.mean(a.output["fdl_r2"]) > 0.9 and a.die_id not in exclude_die_ids
    ]
    return analyses, [
        (a.output["voltage_V_source"], a.output["fdl_dB_cm"]) for a in analyses
    ]


def _loss_key_plot(loss_dict):
    fig = plt.figure()
    keys = list(loss_dict.keys())
    plt.bar(keys, [loss_dict[key].total for key in loss_dict])
    plt.ylabel("Loss (dB)")
    plt.xlabel("Path label")
    plt.close()
    return fig


def _loss_split_plot(loss_split, device, total, labels=None, xlabel=None, logx=False):
    fig = plt.figure()
    bottom = 0
    for loss_type, val in loss_split.items():
        val = val["total_loss"] if isinstance(val, dict) else val
        if labels is not None:
            plt.bar(
                labels,
                val,
                width=labels / 4 if logx else 0.8,
                label=loss_type,
                bottom=bottom,
            )
        else:
            plt.bar(
                "loss",
                val,
                width=labels / 4 if logx else 0.8,
                label=loss_type,
                bottom=bottom,
            )
        bottom += val
    if not np.isscalar(bottom):
        for lbl, b, t in zip(labels, bottom, total):
            plt.text(lbl, b, f"{t:.3e} dB", ha="center")
    plt.title(f"{device} loss split")
    plt.legend()
    plt.ylabel("Loss (dB)")
    plt.xlabel(f"{device} loss (dB)" if xlabel is None else xlabel)
    if logx:
        plt.xscale("log")
        plt.xticks(labels)
        plt.gca().set_xticklabels(labels)
    plt.close()

    return fig


def _icicle_plot(loss_tree: AdditionTree):
    icicle = loss_tree_to_icicle(loss_tree)
    fig = go.Figure(
        go.Icicle(
            labels=[f"{label} dB" for label in icicle.labels],
            parents=icicle.parents,
            values=icicle.vals,
            branchvalues="total",
            root_color="lightgrey",
            textfont_size=20,
        )
    )
    fig.update_layout(margin=dict(t=50, l=25, r=25, b=25))
    return pio.to_json(fig)


def _get_measurement_ids_from_analyses(analyses: list[models.Analysis]):
    analysis_ids = [a.id for a in analyses]
    measurements = models.Measurement.query.join(
        models.measurement_analysis_association
    ).filter(models.measurement_analysis_association.c.analysis_id.in_(analysis_ids))
    return [m.id for m in measurements]
