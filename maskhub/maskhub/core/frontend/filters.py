"""
Define some filters for Jinja
"""

import arrow
import re
from datetime import date, datetime
from flask import render_template
from markupsafe import Markup
import pandas as pd
from itertools import chain

from markdown import markdown
import json
import uuid
from maskhub import naming
from maskhub.mes.queries import get_locations_from_mes


_REGEX_REPLACEMENTS = {
    "id": "ID",
    "Id": "ID",
    "doe": "DOE",
    "Doe": "DOE",
    "klass": "class",
    "Klass": "Class",
    "teststationgroup": "test station group",
    "Teststationgroup": "Test station group",
    "teststation": "test station",
    "Teststation": "Test station",
    "devicegroup": "device group",
    "Devicegroup": "Device group",
    "Heuristicresult": "Heuristic result",
    "heuristicresult": "heuristic result",
    "Cloudjobs": "Cloud Jobs",
    "Cloudjob": "Cloud Job",
    "Metrologyrequest": "Metrology Request",
    "Metrologystation": "Metrology Station",
    "Metrologystep": "Metrology Step",
    "Testsetting": "Test Setting",
    "Standardtest": "Standard Test",
    "Standard Teststatuschange": "Standard Test Status Change",
    "Testrequestgroup": "Test Request Group",
    "Testrequest": "Test Request",
    "Fiberarrayunit": "Fiber Array Unit",
    "Faupart": "FAU Part",
    "Subassemblydefinitionstandardteststatuschange": "Subassembly Definition Standard Test Status Change",
    "Subassemblydefinitionstandardtest": "Subassembly Definition Standard Test",
    "Subassemblydefinition": "Subassembly Definition",
    "Subassemblyrequest": "Subassembly Request",
    "Subassemblytestrequeststatuschanges": "Subassembly Test Request Status Changes",
    "Subassemblytestrequest": "Subassembly Test Request",
    "Validationlotstatuschange": "Validation Lot Status Change",
    "Validationlot": "Validation Lot",
    "Validation": "Validation",  # needed so that it doesn't get replaced with ValIDation on forms
    "Opticalpath": "Optical Path",
    "Coordradiusmap": "Coord Radius Map",
    "Testrunfile": "Test Runfile",
    "Requeststatuschange": "Request Status Change",
    "Waferreceiverequest": "Wafer Receive Request",
    "Speclimitresult": "Spec Limit Result",
    "Speclimit": "Spec Limit",
    "speclimit": "spec limit",
    "_": " ",
}
_DESQL_REGEX = re.compile(f"({'|'.join(map(re.escape, _REGEX_REPLACEMENTS.keys()))})")

IMAGE_FORMATS = {"JPG", "JPEG", "TIF", "TIFF", "PNG", "GIF", "RAW", "EPS", "BMP"}

DEVELOPERS_LIST = [
    "Pete Shadbolt",
    "Mayank Bansal",
    "Enrique Alameda-Basora",
    "Garrett Ross",
    "Anthony Chong",
    "Chris Zuleeg",
    "Viraj Patel",
    "Iremsu Salman",
    "Fake User",
    "Pytest User",
    "Test User",
]

SUBASSEMBLY_REQUEST_ADMIN_LIST = [
    "Davide Tamborini",
    "Faraz Najafi",
    "Thomas Schwartz",
    "Ibrahim Bekar",
    "Hossein Hodaei",
    "Hongyu Deng",
    "Daniel Tran",
    "Enisa Harris",
    "Kasia Placha",
    "YuXiu Zhang",
] + DEVELOPERS_LIST


SUBASSEMBLY_DEFINITION_ADMIN_LIST = [
    "Davide Tamborini",
    "Faraz Najafi",
    "Thomas Schwartz",
    "Robert Yi",
    "Hossein Hodaei",
    "Hongyu Deng",
    "Daniel Tran",
    "Enisa Harris",
    "Kasia Placha",
    "YuXiu Zhang",
    "Monisha Sharma",
] + DEVELOPERS_LIST

SUBSYSTEM_TEAM_LIST = [
    "Davide Tamborini",
    "Garrett Korpinen",
    "Robert Beckman",
    "Jonathan Martin",
    "Tom Dauer",
    "Ronen Taich",
    "Giovanni Vizcarra",
    "Alejandro Ceballos Sanchez",
    "Simon Kheifets",
    "Prosha Vafaei",
    "Ali Salehiomran",
    "Michael Nguyen",
] + DEVELOPERS_LIST

TEST_TEAM_LIST = [
    "Brennan Peterson",
    "Hannon Ayer",
    "Xinran Zhou",
    "Samuel Hardy",
    "Garrett Korpinen",
    "Robert Beckman",
    "Onkar Puranik",
    "Aravind Krishnan",
    "Saba Arash",
] + DEVELOPERS_LIST

DETECTOR_TEAM_LIST = [
    "Vitor Riseti Manfrinato",
    "Chamithri Adikarige",
    "Nick Cockton",
    "Nathan McLaughlin",
    "Sara Kandil",
    "Dale Li",
]

DETECTOR_SR_TEAM = [
    "Hadass Inbar",
    "Sahil Dagli",
    "Areza Sumitro",
    "Andrea Bahgat Shehata",
]

VALIDATION_LOT_ADMIN_LIST = (
    [
        "Vimal Kamineni",
        "George Kovall",
        "Angelita Viejo Rodriguez",
        "Jamie Wooding",
        "Victoria Mercer",
        "Maryann Tung",
        "Alexey Vert",
        "Yong Liang",
        "Nicholas LiCausi",
        "Yogeeswaran Ganesan",
        "Shaunak Mukherjee",
        "Henrik Johansson",
        "FX Musalem (he/him)",
        "Karthik Nagarajan",
        "Henrik Johansson",
    ]
    + DETECTOR_SR_TEAM
    + DEVELOPERS_LIST
)

SR_TEAM_LIST = (
    [
        "Dexter Ibana",
        "Antonio Esquivel",
        "Harold Benigno",
    ]
    + DETECTOR_SR_TEAM
    + DEVELOPERS_LIST
)

SCREENING_ADMIN_LIST = [
    "Mehdi Jadidi",
    "Taha Rajabzadeh",
    "Behzad Khanaliloo",
    "Jagang Park",
    "Jingwei Ling",
    "Jin Lee",
    "Sunil Pai",
    "Shengjie Xie",
] + DEVELOPERS_LIST

# the miniumum number of rows data must have to be treated as dataframe for displaying
DATA_FRAME_MIN_ROWS = 2


def _desql_replace_func(matchobj):
    return _REGEX_REPLACEMENTS[matchobj.group()]


def to_camel_case(snake_str):
    return "".join(x.capitalize() for x in snake_str.lower().split("_"))


def to_snake_case(camel_str):
    return re.sub(r"(?<!^)(?=[A-Z])", "_", camel_str).lower()


def tagify(s):
    """Turn a comma separated list into a bunch of tags"""
    if s is None or not s.strip():
        return Markup("")
    else:
        return Markup(render_template("tags.html", tags=s.split(",")))


def commas(s):
    """Comma add - 1000 -> 1,000"""
    if isinstance(s, int):
        return "{:,}".format(s)
    else:
        return s


def duration(secs):
    if not secs:
        return None
    m, s = divmod(secs, 60)
    h, m = divmod(m, 60)
    d, h = divmod(h, 24)
    h = round(h, 2)
    m = round(m, 2)
    s = round(s, 4)
    duration_str = ""
    if d:
        duration_str += plural(f" {d} day", d)
    if h:
        duration_str += plural(f" {h} hour", h)
    if m:
        duration_str += plural(f" {m} minute", m)
    if s:
        duration_str += plural(f" {s} second", s)
    return duration_str.strip()


def duration_hours(hours):
    if not hours:
        return None
    d, h = divmod(hours, 24)
    h = round(h, 2)
    duration_str = ""
    if d:
        duration_str += plural(f" {d} day", d)
    if h:
        duration_str += plural(f" {h} hour", h)
    return duration_str.strip()


def human_time(ds):
    """X seconds ago, just now, etc"""
    if ds is None:
        return Markup("&mdash;")
    return arrow.get(ds).to("US/Pacific").humanize()


def local_time(ds):
    """Verbose time"""
    if ds is None:
        return Markup("&mdash;")
    return arrow.get(ds).to("US/Pacific").format("dddd Do MMMM YYYY HH:mm")


def human_date(ds):
    """Readble date"""
    if ds is None:
        return Markup("&mdash;")
    return arrow.get(ds).to("UTC").format("dddd Do MMMM YYYY")


def precise_time(ds):
    """Precise time"""
    if ds is None:
        return Markup("&mdash;")
    return arrow.get(ds).to("US/Pacific").format("MM/DD/YY HH:mm:ss")


def local_date(ds):
    if ds is None:
        return Markup("&mdash;")
    return arrow.get(ds).to("US/Pacific").format("MM/DD/YY")


def dual_time(ds):
    """Precise time"""
    if ds is None:
        return Markup("&mdash;")
    return f"{local_time(ds)} ({human_time(ds)})"


def dash(s):
    """If something is None, return &mdash;"""
    if s is False:
        return s
    elif s == 0:
        return s
    elif s is None:
        return Markup("&mdash;")
    else:
        return s


def desql(s, title=True):
    """Tweak a string to make it less SQLy"""
    if title:
        s = s.title()

    return _DESQL_REGEX.sub(_desql_replace_func, s)


def mkdown(s):
    """Convert to markdown"""
    return None if s is None else Markup(markdown(s.strip(), extensions=["mdx_linkify"]))


def indent(s):
    """Indent JSON"""
    return json.dumps(s, indent=2)


def truncmid(s, length=10):
    """Truncate but put the ellipsis in the middle"""
    s = str(s)
    if len(s) <= length:
        return s
    return f"{s[: length // 2]} … {s[-length // 2 :]}"


def detailsify(s, length=100):
    """Render a details"""
    if len(str(s)) > length:
        return Markup(render_template("details.html", value=s))
    return s


def analysis_format(v):
    """Pretty print analysis values"""
    return "{0:0.2f}".format(v)


def plural(s, count=2):
    """Pluralize a noun. Imperfect for now."""
    if type(count) in (tuple, list, set):
        count = len(count)
    try:
        if count == 1:
            return s
        elif s == "analysis" or s == "Analysis":
            return s.replace("is", "es")
        elif s.endswith("s") or s.endswith("sh") or s.endswith("ch") or s.endswith("x") or s.endswith("z"):
            return s + "es"
        elif s.endswith("y") and not s.endswith("day"):
            return s[:-1] + "ies"
        else:
            return s + "s"
    except TypeError:
        return s


def longname(s, length=40):
    """Handle very long names"""
    truncated = truncmid(s, length)
    return Markup(render_template("long_name.html", truncated=truncated, full=s))


def wafermap_format(value):
    """Formats values for the wafermap view"""
    if isinstance(value, dict):
        return {k: wafermap_format(v) for k, v in value.items()}
    elif isinstance(value, list):
        return ", ".join(str(wafermap_format(i)) for i in value)
    elif isinstance(value, bool):
        return value
    elif isinstance(value, float):
        return f"{value:.4g}"
    else:
        return value


def highlight_lot_id(s):
    """Highlights a lot ID"""
    parsed_id = naming.parse_lot_id(s)
    if not parsed_id:
        return s
    return Markup(render_template("lot/psiq_lot_id.html", **parsed_id))


def is_image_format(file_extension: str) -> bool:
    return file_extension.upper().lstrip(".") in IMAGE_FORMATS


def is_dict(value) -> bool:
    if isinstance(value, dict):
        return True
    return False


def sort_with_default(objects: list, key: str, default):
    return sorted(objects, key=lambda obj: getattr(obj, key, None) if getattr(obj, key, None) else default)


def is_subassembly_definition_admin(user_name: str):
    return user_name in SUBASSEMBLY_DEFINITION_ADMIN_LIST


def is_subassembly_request_admin(user_name: str):
    return user_name in SUBASSEMBLY_REQUEST_ADMIN_LIST


def is_screening_admin(user_name: str):
    return user_name in SCREENING_ADMIN_LIST


def is_subsystem_contact(user_name: str):
    return user_name in SUBSYSTEM_TEAM_LIST


def is_validation_lot_admin(user_name: str):
    return user_name in VALIDATION_LOT_ADMIN_LIST


def is_sr_team_member(user_name: str):
    return user_name in SR_TEAM_LIST


def is_dataframe(data) -> bool:
    try:
        lengths = [len(v) for v in data.values()]
        if not all(length == lengths[0] for length in lengths):
            return False
        df = pd.DataFrame(data)
        if df.shape[0] < DATA_FRAME_MIN_ROWS:
            return False
        return True
    except Exception:
        return False


def to_dataframe_html(
    value, classes="table mt-2 bt-1 table-sm table-hover small table-bordered table-striped output-dataframe", index=False
):
    try:
        df = pd.DataFrame(value)
        df.columns = [col.replace("_", " ").title() for col in df.columns]

        html = df.to_html(classes=classes, index=index, border=0, justify="left")

        # Inject <colgroup> to control column widths (first column = 40%)
        colgroup = '<colgroup><col style="width: 40%;"><col></colgroup>'
        html = html.replace("<thead>", colgroup + "<thead>", 1)

        return Markup(html)
    except Exception as e:
        return f"<pre> Unable to display output data as a dataframe with error: {e}</pre>"


def spec_to_html(spec: dict, show_index: bool = False, classes: str | None = None):
    """
    Convert the nested 'spec' dictionary into a coloured HTML table.
    Returns Markup(html) so it can be used in a Jinja template with
    the ``| safe`` filter.
    """

    if classes is None:
        classes = "table mt-2 bt-1 table-sm table-hover small table-bordered table-striped output-dataframe"

    # -----------------------------------------------------------------------
    # Build the data matrix
    # -----------------------------------------------------------------------

    all_bins = sorted({b for fom in spec.values() for b in fom})
    foms = sorted(spec)

    # Build a plain dataframe first
    data = {}
    for bin_name in all_bins:
        data[bin_name] = [
            "<br>".join(chain(spec[fom].get(bin_name, {}).get("P", []), spec[fom].get(bin_name, {}).get("F", []))) for fom in foms
        ]

    df = pd.DataFrame(data, index=foms).replace("", pd.NA)
    df = df.dropna(how="all")

    # first column now = row name
    df.reset_index(names="FOM", inplace=True)

    # -----------------------------------------------------------------------
    # Build a style-mask dataframe
    # -----------------------------------------------------------------------

    # colour-decider for a single cell
    def _colour(fom_raw: str, bin_name: str) -> str:
        cell = spec.get(fom_raw, {}).get(bin_name, {"P": [], "F": []})
        p, f = bool(cell["P"]), bool(cell["F"])
        if p and not f:
            return "background-color:#d4edda;"  # green
        if f and not p:
            return "background-color:#f8d7da;"  # red
        if not p and not f:
            return "background-color:#D3D3D3;"  # grey
        return ""

    # mask with the same shape as df, default ''
    styles = pd.DataFrame("", index=df.index, columns=df.columns)

    # spec is still ordered
    for view_row, fom_raw in zip(df.index, df["FOM"]):
        for col in df.columns:
            # never color the name column
            if col == "FOM":
                continue
            styles.loc[view_row, col] = _colour(fom_raw, col)

    # -----------------------------------------------------------------------
    # Convert to HTML with pandas Styler
    # -----------------------------------------------------------------------

    # a nicer title-case index, then make it a **column**
    # df.index = [idx.replace("_", " ").title() for idx in df.index]

    styler = (
        df.style.apply(lambda _: styles, axis=None)  # cell colours
        .set_table_attributes(f'class="{classes}"')  # bootstrap classes
        .set_table_styles([dict(selector="th", props=[("text-align", "left")])], overwrite=False)
    )

    # hide the autogenerated integer index
    if not show_index:
        styler = styler.hide(axis="index")

    html = styler.to_html()

    # identical col-width hack similar to `to_dataframe_html`
    colgroup = '<colgroup><col style="width: 40%;"><col></colgroup>'
    html = html.replace("<thead>", colgroup + "<thead>", 1)

    return Markup(html)


def has_attr(obj, attr):
    return hasattr(obj, attr)


def is_date_after(compare_date, compare_to_str):
    try:
        compare_to = datetime.strptime(compare_to_str, "%Y-%m-%d").date()
        if isinstance(compare_date, datetime):
            return compare_date.date() >= compare_to
        elif isinstance(compare_date, date):
            return compare_date >= compare_to
    except Exception:
        return False


def init_app(app):
    """Register all the Jinja filters on the app"""
    app.jinja_env.filters["tagify"] = tagify
    app.jinja_env.filters["commas"] = commas
    app.jinja_env.filters["human_time"] = human_time
    app.jinja_env.filters["human_date"] = human_date
    app.jinja_env.filters["local_time"] = local_time
    app.jinja_env.filters["precise_time"] = precise_time
    app.jinja_env.filters["dual_time"] = dual_time
    app.jinja_env.filters["dash"] = dash
    app.jinja_env.filters["desql"] = desql
    app.jinja_env.filters["indent"] = indent
    app.jinja_env.filters["mkdown"] = mkdown
    app.jinja_env.filters["all"] = all
    app.jinja_env.filters["any"] = any
    app.jinja_env.filters["truncmid"] = truncmid
    app.jinja_env.filters["longname"] = longname
    app.jinja_env.filters["plural"] = plural
    app.jinja_env.filters["duration"] = duration
    app.jinja_env.filters["duration_hours"] = duration_hours
    app.jinja_env.filters["highlight_lot_id"] = highlight_lot_id
    app.jinja_env.filters["local_date"] = local_date
    app.jinja_env.filters["details"] = detailsify
    app.jinja_env.filters["wafermap_format"] = wafermap_format
    app.jinja_env.filters["is_image_format"] = is_image_format
    app.jinja_env.filters["is_dict"] = is_dict
    app.jinja_env.filters["sort_with_default"] = sort_with_default
    app.jinja_env.filters["is_subassembly_definition_admin"] = is_subassembly_definition_admin
    app.jinja_env.filters["is_subassembly_request_admin"] = is_subassembly_request_admin
    app.jinja_env.filters["is_screening_admin"] = is_screening_admin
    app.jinja_env.filters["is_subsystem_contact"] = is_subsystem_contact
    app.jinja_env.filters["is_validation_lot_admin"] = is_validation_lot_admin
    app.jinja_env.filters["is_sr_team_member"] = is_sr_team_member
    app.jinja_env.filters["is_dataframe"] = is_dataframe
    app.jinja_env.filters["spec_to_html"] = spec_to_html
    app.jinja_env.filters["to_dataframe_html"] = to_dataframe_html
    app.jinja_env.filters["hasattr"] = has_attr
    app.jinja_env.filters["is_date_after"] = is_date_after
    app.add_template_global(lambda: f"node{uuid.uuid4()}", "uuid")
    app.add_template_global(get_locations_from_mes, name="mes_locations")
    app.add_template_global(date.today, name="today")


if __name__ == "__main__":
    print(local_time(arrow.now()))
