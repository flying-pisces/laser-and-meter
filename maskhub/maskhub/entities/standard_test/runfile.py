from flask import (
    flash,
    redirect,
    request,
    url_for,
    send_file
)
import re
import time
from hashlib import md5
from maskhub import models, storage
from maskhub.core.auth.startup import get_current_user
from maskhub.entities.standard_test.status_changes import make_standard_test_status_change
from maskhub.testrunfile_autogen import generator
from maskhub.entities.run import runfile_parser


DEFAULT_TEST_TIME_PER_DEVICE = 10


def generate_runfile(standardtest_id):
    standardtest = models.StandardTest.query.get_or_404(standardtest_id)

    wafer_die = request.form.get("waferdie")
    if wafer_die == "wafer":
        filename = f"{standardtest.name}_wafer_"
        is_wafer = True
    else:
        filename = f"{standardtest.name}_die_"
        is_wafer = False

    test_type = request.form.get("testtype")
    if test_type == "electrical":
        filename += f"electrical_runfile_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"
        is_optical_only = False
        is_electrical_only = True
    elif test_type == "optical":
        filename += f"optical_runfile{time.strftime('%Y%m%d_%H%M%S')}.xlsx"
        is_optical_only = True
        is_electrical_only = False
    else:
        filename += f"eo_runfile_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"
        is_optical_only = False
        is_electrical_only = False

    template = generator.Template(
        mask_id=standardtest.mask.id,
        device_groups=standardtest.device_groups,
        is_wafer=is_wafer,
        is_optical_only=is_optical_only,
        is_electrical_only=is_electrical_only,
    )
    content = template.write()
    try:
        test_duration = get_test_runfile_duration(content)
    except Exception as e:
        flash(f"Failed to estimate test duration. {str(e)}", category="danger")
        test_duration = 0
    runfile = models.StandardTestRunFile(
        filename=filename,
        hash=md5(content.read()).hexdigest(),
        standardtest_id=standardtest_id,
        test_duration=test_duration
    )
    models.db.session.add(runfile)
    models.db.session.commit()

    content.seek(0)
    storage.store_runfile_file(standardtest, runfile, content)

    message = f"Generated runfile as '{runfile.filename}'"
    make_standard_test_status_change(standardtest_id, message, get_current_user().id)
    if request.referrer:
        flash(message)
        return redirect(url_for("frontend.standardtest", standardtest_id=standardtest_id))


def get_test_runfile_duration(runfile, die_level: bool = True):
    workbook = runfile_parser.parse_runfile(runfile)
    material = runfile_parser.get_material(workbook)
    objects = runfile_parser.get_objects(material)
    runs = list(runfile_parser.get_runs(workbook))
    device_lists = list(runfile_parser.get_devices(workbook, mask=objects["mask"]))
    test_times = get_test_durations_per_sheet(device_lists)

    if die_level:
        return round(sum(test_times.values()) / len(test_times), 2)
    else:
        total_test_duration = 0
        for name, t in test_times.items():
            if run := next((item for item in runs if item['name'] == name), None):
                total_test_duration += len([d for d in run['dies'] if d["to_test"]]) * t
        return round(total_test_duration, 2)


def get_better_name(name):
    name = re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()

    acronyms = {
        "_i_v": "_iv",
        "_m_t_c": "_mtc",
        "_smu2612_b": "_smu2612b",
        "_sw707_b": "_sw707b",
        "d_e1_": "de1_",
        "f_d_s_o_i_": "fdsoi_",
        "_p_c_r": "_pcr",
        "o_b_r_": "obr_",
        "obr_trace": "obr"
    }

    for key, val in acronyms.items():
        name = name.replace(key, val)
    return name


def get_test_durations_per_sheet(device_lists):
    test_durations = dict()
    for dl in device_lists:
        test_duration = 0
        test_methods = get_test_time_multipliers(dl)
        unique_test_methods = set(n for n, m in test_methods)
        for name in unique_test_methods:
            better_name = get_better_name(name)
            test_method_list = models.TestMethod.query.filter(models.TestMethod.name.endswith(better_name)).all()
            if test_method_list:
                exact_method = [tm for tm in test_method_list if tm.name == better_name]
                test_method = exact_method.pop() if exact_method else test_method_list.pop()
            else:
                test_method = None
            test_method_time = test_method.test_duration if test_method and test_method.test_duration else DEFAULT_TEST_TIME_PER_DEVICE
            test_duration += test_method_time * sum(m for n, m in test_methods if n == name)
        test_durations[dl[0]] = test_duration
    return test_durations


def get_test_time_multipliers(device_list: tuple[str, dict[str, str]]) -> list[tuple[str, float]]:
    test_methods = list()
    for d in device_list[1]:
        test_method = d.get('test_method')
        multiplier = 1
        if d.get("system_api").split(";")[0][-1] == '1':
            if test_setting_name := d.get("test_conditions_KeysightLMS"):
                test_setting_name = test_setting_name.split("=")[1].strip("'")
                test_setting = models.TestSetting.query.filter(models.TestSetting.name == test_setting_name).one_or_none()
                multiplier *= test_setting.test_time_multiplier if test_setting else 1
        if d.get("system_api").split(";")[1][-1] == '1':
            test_setting_name = d.get("test_conditions_Keithley2612B") or d.get("test_conditions_KeysightB1500")
            if test_setting_name:
                test_setting_name = test_setting_name.split("=")[1].strip("'")
                test_setting = models.TestSetting.query.filter(models.TestSetting.name == test_setting_name).one_or_none()
                multiplier *= test_setting.test_time_multiplier if test_setting else 1
        test_methods.append((test_method, multiplier))
    return test_methods


def get_por_runfile(standardtest_id):
    standardtest = models.StandardTest.query.get_or_404(standardtest_id)
    por_runfile = (
        models.StandardTestRunFile.query.filter(
            models.StandardTestRunFile.standardtest_id == standardtest_id
        )
        .filter(models.StandardTestRunFile.is_por.is_(True))
        .first()
    )

    if not por_runfile:
        flash("Could not find POR runfile for standard test.", category="warning")
        if request.referrer:
            return redirect(request.referrer)
        else:
            return ""

    file = storage.get_runfile_file(standardtest, por_runfile)

    return send_file(
        file,
        as_attachment=True,
        download_name=por_runfile.filename,
    )
