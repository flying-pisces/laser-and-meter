from flask import url_for
from flask import current_app
from maskhub import models
from maskhub.entities.testsite.utils import get_testsite_for_wafer
from maskhub.wafermap.plots import render_colorbar, render_boxplot
from matplotlib import colormaps
from maskhub.wafermap.colormaps import COLORMAPS
from maskhub.wafermap.queries import get_measurements, analysis_query

CSS_RGBA = "rgba({:},{:},{:},{:})"


def wafermap(wafer, form):
    """Create a datastructure that will allow us to render a wafermap"""
    # Get the testsite, if it exists
    testsite = get_testsite_for_wafer(wafer)

    # Wrangle some data structures
    testsite_wafer_dies = testsite.wafer_dies if testsite and testsite.wafer_dies else {}
    testsite_wafer_die_lookup = {(d["x"], d["y"]): d for d in testsite_wafer_dies}
    testsite_coords = set(testsite_wafer_die_lookup.keys())
    wafer_die_lookup = {(d.x, d.y): d for d in wafer.dies}
    wafer_coords = set(wafer_die_lookup.keys())
    die_coords = testsite_coords | wafer_coords

    # Make form data objecty for easier access
    options = type("options", (object,), form.data)

    # Fetch all the measurements for this wafer
    all_objects = list(_get_objects(wafer, options))

    # Methods for building dies in different render modes
    die_methods = {
        "measurement": _get_die_measurement,
        "analysis_plot": _get_die_analysis_plot,
        "analysis_value": _get_die_analysis_value,
    }

    # Generate the wafer map
    output = {}
    for coord in list(die_coords):
        maskhub_die = wafer_die_lookup.get(coord)
        objects = [o for o in all_objects if o["coord"] == coord]
        die = die_methods[form.mode.data](options, maskhub_die, objects) if objects else {}
        die.update(
            multiple=len(objects) > 1,
            maskhub_die=maskhub_die,
            mes_id=testsite_wafer_die_lookup.get(coord, {}).get("mes_id"),
            objects=objects,
        )
        output[coord] = die

    # Compute the bounding box to make rendering easier
    bounding_box = get_bounding_box(output)

    # Add a heatmap
    colorbar = None
    if form.mode.data in ("analysis_value") and all_objects:
        values = [o.get("value") for o in all_objects]
        try:
            max_val = max(values)  # noqa
            min_val = min(values)  # noqa
        except TypeError:
            max_val = None
            min_val = None
        colorbar = render_colorbar(max_val, min_val, options.colormap, values)
        for k, die in output.items():
            if not output[k].get("background_color"):
                color = _get_heatmap_color(die, max_val, min_val, options.colormap)
                output[k]["background_color"] = color

    # Return a big dictionary containing the wafermap object, the bounding box, and maybe some other stuff
    return dict(
        wafermap=output,
        box=bounding_box,
        colorbar=colorbar,
        empty=len(all_objects) == 0,
    )


def _get_heatmap_color(die, max_val, min_val, colormap_name):
    """Get the color of a tile in the heatmap"""
    cmap = colormaps[colormap_name or COLORMAPS[0]]
    if not (die.get("objects") and len(die["objects"])) == 1:
        return "lightgray"
    try:
        val = die["objects"][0].get("value")
        normalized = (val - min_val) / (max_val - min_val)
        c = cmap(normalized)
        color = (c[0] * 255, c[1] * 255, c[2] * 255, c[3])
        return CSS_RGBA.format(*color)
    except (TypeError, ValueError, ZeroDivisionError):
        return "lightgray"


def _get_objects(wafer, form):
    """
    Get all the objects that will be displayed on dies.
    Should return a list of dicts where at a minimum each dict has a "coord" key
    """
    if form.mode == "measurement":
        return get_measurements(wafer.id, form)
    elif form.mode == "analysis_plot":
        return _get_analyses(wafer.id, form)
    elif form.mode == "analysis_value":
        return _get_analysis_values(wafer.id, form)
    raise ValueError("Unregcognized wafermap mode")


def _get_analyses(wafer_id, form):
    """Get all analyses relevant to a wafermap view"""
    query = analysis_query(wafer_id, form)
    for id, fn, did, x, y in query.all():
        yield dict(
            id=id,
            function_name=fn,
            die_id=did,
            coord=(x, y),
            img_url=url_for("frontend.analysis_thumbnail", analysis_id=id),
        )


def _extract_analysis_value(key, list_index, data):
    """Extracts values from analysis.output"""
    key = key.split(".")
    value = data.copy()
    for i in key:
        value = value.get(i)
    if list_index in {-1, None}:
        return value
    if isinstance(value, list):
        return value[list_index]
    return value


def _get_analysis_values(wafer_id, form):
    """Get all analysis values"""
    query = analysis_query(
        wafer_id,
        form,
        [
            models.Analysis.id,
            models.Die.id,
            models.Die.x,
            models.Die.y,
            models.Analysis.output,
        ],
    )

    key = form.analysis_key
    extra_key = form.analysis_extra_value_key
    list_index = form.analysis_list_index

    # Return a list of dicts
    for id, did, x, y, output in query.all():
        yield dict(
            id=id,
            die_id=did,
            coord=(x, y),
            value=_extract_analysis_value(key, list_index, output),
            extra_value=_extract_analysis_value(extra_key, list_index, output),
            img_url=url_for("frontend.analysis_thumbnail", analysis_id=id),
        )


def get_bounding_box(wafermap):
    """Compute a bounding box for the wafermap"""
    x_values = [x for x, _ in wafermap if x is not None]
    y_values = [y for _, y in wafermap if y is not None]

    min_x, max_x = _min_max(x_values)
    min_y, max_y = _min_max(y_values)

    return [[min_x, min_y], [max_x, max_y]]


def _min_max(values):
    if values:
        return min(values), max(values)

    return 0, 0


def _search_filters(root, options):
    """Helps construct a search in Maskhub search syntax"""
    if root:
        yield root
    if options.run and options.run != -1:
        yield f"measurement.run_id={options.run}"
    if options.device_group and options.device_group != -1:
        yield f"devicegroup.id={options.device_group}"
    if options.device and options.device != -1:
        yield f"device.id={options.device}"
    if options.measurement_type and options.measurement_type not in ("any", -1):
        yield f'measurement.type="{options.measurement_type}"'


def _construct_search_url(model_name, options, root=""):
    """Constructs a search URL"""
    search = " ".join(_search_filters(root, options))
    endpoint = "frontend." + current_app.search.get(model_name).endpoint
    return url_for(endpoint, search=search)


def _get_die_measurement(options, die, die_objects):
    """Get a dict-representation of a die in "measurement" mode"""
    badge = "wafer/wafermap/measurement_badge.html"
    if len(die_objects) == 1:
        url = url_for("frontend.measurement", measurement_id=die_objects[0].get("id"))
        return dict(badge_template=badge, click_url=url)
    else:
        url = _construct_search_url("measurement", options, f"die.id={die.id}")
        return dict(badge_template=badge, click_url=url)


def _get_die_analysis_plot(options, die, die_objects):
    """Get a dict-representation of a die in "measurement" mode"""
    single_url = url_for("frontend.analysis", analysis_id=die_objects[0].get("id"))
    multi_url = _construct_search_url("analysis", options, f"analysis.die_id={die.id}")
    return dict(
        badge_template="wafer/wafermap/analysis_badge.html",
        metadata_template=None,
        click_url=single_url if len(die_objects) == 1 else multi_url,
    )


def _get_die_analysis_value(options, die, die_objects):
    """Get a dict-representation of a die in "analysis value" mode"""
    template = "wafer/wafermap/analysis_value.html"
    if len(die_objects) == 1:
        url = url_for("frontend.analysis", analysis_id=die_objects[0].get("id"))
        return dict(click_url=url, template=template)
    else:
        root = f"measurement.die_id={die.id}"
        url = _construct_search_url("analysis", options, root)
        return dict(
            click_url=url,
            template=template,
            boxplot=render_boxplot([o["value"] for o in die_objects]),
            background_color="white",
        )
