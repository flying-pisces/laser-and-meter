"""
Code to autogenerate a test runfile from a test request or standard test
"""

import io
import json
from typing import Union

import numpy as np
import os
import pandas as pd
import re
from sqlalchemy.orm import load_only
import tempfile

from maskhub import models
from maskhub.excel import copy_cell_attributes, copy_sheet_images
from maskhub.storage import get_runfile_file, store_request_runfile
from maskhub.testrunfile_autogen.config import (
    COLUMN_ORDER,
    add_settings_to_config_defaults,
    fine_device_assignments,
    veryfine_device_assignments,
    ultrafine_device_assignments,
)
from pandas.io.excel._base import ExcelFile
from openpyxl import load_workbook
from openpyxl.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet


IGNORED_SHEETS_FOR_POR_STANDARD_TESTS = {
    "Material",
    "Runs",
}
INHERITED_MATERIAL_SHEET_HEADERS = [
    "home_device_id",
    "home_device_mask_x_um",
    "home_device_mask_y_um",
    "Notch Angle (degrees)",
    "Mask to DFT Delta Angle (degrees)",
]
EXPANDED_MATERIAL_SHEET_FIELDS = [
    "Notch Angle (degrees)",
    "Mask to DFT Delta Angle (degrees)",
]

IGNORE_ALIGNMENT_PORTS_EXTRACTION_DEVICE_WILDCARDS = [
    "_CB",
]

IGNORED_PLACEHOLDER_KEYWORDS = [
    "--",
    "No default notch angle under mask",
    "No default DFT angle under mask",
    "No default home device under mask",
]


class Template:
    """Used for generating partial TRF's from a given standard test

    The omitted information in the template is the information coming from a given test request.
    The advantage of using a template to generate a TRF is that you do not need to wait on a test request to be
    submitted in order to debug or pipe-clean before a test is run. This allows Test & Measurement to sync with
    design teams much earlier than when the material arrives a PsiQuantum for testing.

    Omitted information
    ----------------------------
    Material Tab:
        Run ID: None
        Cassette: None
        Lot ID: None
        Slot: None
        Wafer ID: None
    Runs Tab:
        Temperature: None
        Slot: None
        Die Selection: All "Y"

    """

    def __init__(
        self,
        mask_id: int,
        attenuator_name: str = "KeysightN776XA",
        lms_name: str = "KeysightLMS",
        optical_ports_name: str = "DiConMXR",
        polarization_name: str = "KeysightN7786C",
        smu_name: str = "KeysightB1500",
        switch_name: str = "KeysightB2200",
        device_groups: list[models.DeviceGroup] = None,
        is_wafer: bool = True,
        is_optical_only: bool = False,
        is_electrical_only: bool = False,
        device_sheet: pd.DataFrame | None = None,
        setting_sheet: pd.DataFrame | None = None,
        standard_test_runfile: Workbook | None = None,
    ):
        self.attenuator_name = f"test_conditions_{attenuator_name}"
        self.lms_name = f"test_conditions_{lms_name}"
        self.optical_ports_name = f"test_conditions_{optical_ports_name}"
        self.polarization_name = f"test_conditions_{polarization_name}"
        self.smu_name = smu_name
        self.switch_name = switch_name
        self.is_wafer = is_wafer
        self.is_optical_only = is_optical_only
        self.is_electrical_only = is_electrical_only
        self.oo_str = "Spectrum"
        self.elec_str = f"IVSweepSmu{self.smu_name.replace('Keysight', '')}Sw{self.switch_name.replace('Keysight', '')}"
        self.eo_str = f"SpectrumIVSmu{self.smu_name.replace('Keysight', '')}Sw{self.switch_name.replace('Keysight', '')}"
        self.mask_id = mask_id
        self.mask = models.Mask.query.get_or_404(self.mask_id)
        self.project_id = self.mask.project_id
        self.project_name = models.Project.query.get_or_404(self.project_id).name
        self.testsite_id = self.mask.testsite_id
        self.die_list_dirty = models.Testsite.query.get_or_404(self.testsite_id).wafer_dies
        self.cells = (
            models.Cell.query.filter(models.Cell.mask_id == self.mask_id)
            .join(models.Device, models.Device.cell_id == models.Cell.id)
            .enable_eagerloads(False)
            .options(load_only(models.Cell.meta))
            .all()
        )
        self.material_sheet = self.make_material_sheet()
        self.runs_sheet = self.make_runs_sheet()
        if device_sheet is not None:
            self.device_sheet = device_sheet
        elif device_groups:
            self.device_sheet = self.make_device_sheet(device_groups)
        else:
            self.device_sheet = self.make_device_sheet(
                models.DeviceGroup.query.filter(models.DeviceGroup.mask_id == self.mask_id).enable_eagerloads(False).all()
            )
        if setting_sheet is not None:
            self.setting_sheet = setting_sheet
        else:
            self.setting_sheet = add_settings_to_config_defaults([])
        self.standard_test_runfile = standard_test_runfile

    def make_device(self, cell: dict, group: models.DeviceGroup) -> dict:
        """Returns one row of test run file that is equal to one device

        We assume that all optical tests are c-band centered at 1560nm and alignment will happen through the
        first channel pair listed in the manifest. For electrical testing, we assume that the default electrical
        current of 1.1mA is not enough to damage any devices.

        Args:
            cell (dict): The cell metadata from the manifest
            group (models.DeviceGroup): The parent device group of the device

        Returns:
            dict: A dictionary where keys are columns and values are out in to the TRF's row for the given device

        Todo:
            Add support for detector and actives testing

        """

        device_type = cell.get("device_type") or "None"

        this_device = dict(
            device_group_id=group.name,
            device_id=cell["device_id"],
            device_mask_x_um=cell["x"],
            device_mask_y_um=cell["y"],
            align_optical_mask_x_um=cell.get("align_optical_mask_x_um"),
            align_optical_mask_y_um=cell.get("align_optical_mask_y_um"),
            align_electrical_mask_x_um=cell.get("align_electrical_mask_x_um"),
            align_electrical_mask_y_um=cell.get("align_electrical_mask_y_um"),
            probe_cage_electrical_ports=cell.get("probe_cage_electrical_ports"),
            analysis_method=cell.get("test_type"),
            analysis_keys=cell.get("analysis_keys"),
            test_method=self.get_test_method_for_device(cell),
            device_metadata=f"design='{device_type}'; experiment='standard'",
        )

        this_device[self.lms_name] = "device_type='"

        # If the device is either Optical or Electro-optical then populate its information
        if this_device["test_method"] == self.oo_str or this_device["test_method"] == self.eo_str:
            this_device[self.attenuator_name] = "channel=[1]; attenuation=[0]"
            (this_device[self.optical_ports_name], this_device[self.polarization_name]) = self.get_optical_pairs_and_polarization(cell)
            try:
                in_port = this_device[self.optical_ports_name].split("opt_io=[[in=[")[1][0:2].replace("]", "")
                out_port = this_device[self.optical_ports_name].split(f"opt_io=[[in=[{in_port}],out=[")[1][0:2].replace("]", "")  # noqa
            except AttributeError:
                in_port, out_port = "", ""

            align_in_port, align_out_port = self.extract_alignment_ports_from_device(cell)
            if this_device["test_method"] == self.oo_str:
                this_device["system_api"] = (
                    f"optical=1;electrical=0;opt_io=[[in=[{align_in_port or in_port}], out=[{align_out_port or out_port}]]]"  # noqa
                )
            else:
                this_device["system_api"] = (
                    f"optical=1;electrical=1;opt_io=[[in=[{align_in_port or in_port}], out=[{align_out_port or out_port}]]]"  # noqa
                )

            wavelength = self.get_wavelength_from_cell(cell)

            if group and group.test_setting:
                this_device[self.lms_name] += group.test_setting.name
            else:
                this_device[self.lms_name] += self.get_resolution_for_device(this_device["device_id"], device_type, wavelength)

            if this_device["test_method"] == self.oo_str:
                (
                    this_device[f"test_conditions_{self.smu_name}"],
                    this_device[f"test_conditions_{self.switch_name}"],
                ) = None, None

        # If the device is Electrical or Electro-optical the populate its information
        if this_device["test_method"] == self.elec_str or this_device["test_method"] == self.eo_str:
            if this_device["test_method"] == self.elec_str:
                this_device["system_api"] = "optical=0;electrical=1"
                this_device[self.lms_name] = None
                this_device[self.polarization_name] = None
                this_device[self.attenuator_name] = None
                this_device[self.optical_ports_name] = None
            (
                this_device[f"test_conditions_{self.smu_name}"],
                this_device[f"test_conditions_{self.switch_name}"],
            ) = self.get_electrical_pairs_and_settings(cell)
        return this_device

    @staticmethod
    def extract_alignment_ports_from_device(cell: dict) -> tuple[str, str] | tuple[None, None]:
        search_key = "alignment_optical_ports" if cell.get("alignment_optical_ports") else "align_optical_ports"

        if (
            not isinstance(cell, dict)
            or not cell.get(search_key, "").strip()
            or any(key in cell["device_id"] for key in IGNORE_ALIGNMENT_PORTS_EXTRACTION_DEVICE_WILDCARDS)
        ):
            return None, None
        else:
            ports_str = cell[search_key]
            if ports_str:
                try:
                    temp = ports_str.split("],")
                    in_port = int(re.sub("[^0-9]", "", temp[0]))
                    out_port = int(re.sub("[^0-9]", "", temp[1]))
                    return str(in_port), str(out_port)
                except IndexError:
                    temp = ports_str.split(",")
                    in_port = int(re.sub("[^0-9]", "", temp[0]))
                    out_port = int(re.sub("[^0-9]", "", temp[1]))
                    return str(in_port), str(out_port)

    @staticmethod
    def get_electrical_pairs_and_settings(cell: dict) -> tuple[str, str]:
        """Returns formatted strings for tying electrical settings to devices

        Args:
            cell (dict): The cell metadata from the manifest

        Returns:
            tuple (str, str): Formatted strings for testing electrical pads (SMU, Switch)

        Example:
            HPS_E6_SOURCE_Metal_Pads_Group_1_1 (#7772787)
            --------------------------------
            Input:
                cell = {
                    TEG: "TEG_EC",
                    device_id: "HPS_E6_SOURCE_Metal_Pads_Group_1_1",
                    device_group_id: "HPS_E6",
                    device_mask_x_um: -475,
                    device_mask_y_um: -6854,
                    probe_cage_electrical_ports: "[P05,force_hi],[P06,force_lo]",
                    ...,
                }
            Output:
                (
                    "device_type='electrical_default_2wire'"
                    "device_type='electrical_default_2wire';force_hi=[5];force_lo=[6]"
                )

        """

        out_str = "device_type='electrical_"
        out_pads = []
        if cell.get("probe_cage_electrical_ports") is not None:
            pads_str = cell["probe_cage_electrical_ports"].casefold().replace(" ", "")
            pads = pads_str.split("],[")
            if len(pads) > 4:
                out_str += "default_4wire'"
            else:
                out_str += "default_2wire'"
            for pad in pads:
                if "force" in pad:
                    tp = "force"
                elif "sense" in pad:
                    tp = "sense"
                else:
                    return pad, pad
                split = pad.split(tp)
                ports = list(filter(None, split[0].split(",")))
                ports_str = ""
                for port in ports:
                    ports_str += f"{str(int(re.sub('[^0-9]', '', port)))},"
                label = tp + split[1].strip().replace("[", "").replace("]", "") + "=[" + ports_str[:-1] + "]"
                out_pads.append(label)
        else:
            return None, None

        smu_setting = out_str
        out_str += ";" + ";".join(po for po in out_pads)

        return smu_setting, out_str

    @staticmethod
    def get_optical_pairs_and_polarization(cell: dict) -> (str, str):
        """Returns properly formatted optical channel pairs and polarization given cell metadata

        By default, the generator will combine any port combinations in the manifest to fully utilize
        the 8 channel power meters on the CM300 wafer probers. The number of 'TE' or 'TM' polarization states
        should match the number of optical pairs being tested.

        Args:
            cell (dict): The cell metadata from the manifest

        Returns:
            tuple (str, str): Formatted strings for testing optical ports with TE/TM states

        Example:
            OPCM_WG350_RING_COPY_1 (#7712663)
            --------------------------------
            Input:
                cell = {
                    "optical_ports": "[GC1, GC4] [GC2, GC3]",
                    "polarization_input": "TE",
                    ...,
                    "TEG": "TEG_SHIELD_LR",
                    "#_gc": 6,
                    "device_id": "OPCM_WG350_RING_COPY_1",
                    "center_wavelength_nm": 1560,
                }
            Output:
                (
                    "opt_io=[[in=[1],out=[4]],[in=[2],out=[3]]]",
                    "polarization_input=['TE','TE']"
                )

        """
        out_ports = "opt_io=["
        pol_out = "polarization_input=["
        out_df = pd.DataFrame(columns=["in_port", "out_port"])

        if cell.get("probe_cage_optical_ports") is not None:
            ports_str = cell["probe_cage_optical_ports"]
            pairs = ports_str.split(";")
            for pair in pairs:
                if pair != "":
                    temp = pair.split("],")
                    pol = temp[0].split(",")[1].strip()
                    in_port = int(re.sub("[^0-9]", "", temp[0]))
                    out_port = int(re.sub("[^0-9]", "", temp[1]))
                    if in_port not in out_df["in_port"].values:
                        out_df.loc[len(out_df)] = [in_port, [out_port]]
                        pol_out += "'" + pol + "',"
                    else:
                        index = out_df.index[out_df["in_port"] == in_port]
                        out_df.iloc[index]["out_port"][index[0]].append(out_port)
        elif cell.get("optical_ports") is not None:
            ports_str = cell.get("optical_ports")
            pairs = ports_str.split("]")[:-1]
            if cell.get("polarization") is not None:
                pol = cell.get("polarization")
            elif cell.get("polarization_input") is not None:
                pol = cell.get("polarization_input")
            else:
                pol = None
            for pair in pairs:
                try:
                    temp = pair.split(",")
                    in_port = re.sub("[^0-9]", "", temp[0])
                    out_port = re.sub("[^0-9]", "", temp[1])
                except IndexError:
                    temp = pair.split(" ")
                    in_port = re.sub("[^0-9]", "", temp[0])
                    out_port = re.sub("[^0-9]", "", temp[1])
                if in_port not in out_df["in_port"].values:
                    out_df.loc[len(out_df)] = [in_port, [out_port]]
                    pol_out += "'" + pol + "',"
                else:
                    index = out_df.index[out_df["in_port"] == in_port]
                    out_df.iloc[index]["out_port"][index[0]].append(out_port)
        else:
            return None, None

        for row in out_df.iterrows():
            input_str = f"[in=[{row[1]['in_port']}],out=["
            for port in row[1]["out_port"]:
                input_str += f"{port},"
            out_ports += input_str[:-1] + "]],"

        return out_ports[:-1] + "]", pol_out[:-1] + "]"

    def get_test_method_for_device(self, cell: dict) -> str:
        """Returns a test method name based on the device's optical and electrical ports

        Args:
            cell (dict): The cell metadata from the manifest

        Returns:
            str: Either the optical/electrical/electro-optical test method name

        """

        test_method = cell.get("test_type")

        if test_method is not None:
            if (test_method.casefold() == "optical_spectrum".casefold()) or (test_method.casefold() == "spectrum".casefold()):
                test_method = self.oo_str
            elif test_method.casefold() == "electrical_iv".casefold() or test_method.casefold() == "electrical-iv".casefold():
                test_method = self.elec_str
            elif test_method.casefold() == "spectrum-iv".casefold() or test_method.casefold() == "spectrum_iv".casefold():
                test_method = self.eo_str
        else:
            if cell.get("probe_cage_electrical_ports") is None:
                test_method = self.oo_str
            elif cell.get("optical_ports") is None and cell.get("probe_cage_optical_ports") is None:
                test_method = self.elec_str
            else:
                test_method = self.eo_str

        if self.is_optical_only and test_method == self.eo_str:
            test_method = self.oo_str
        if self.is_electrical_only and test_method == self.eo_str:
            test_method = self.elec_str

        return test_method

    @staticmethod
    def get_wavelength_from_cell(cell: dict) -> int:
        """Returns the given wavelength of a device from the cell meta

        Args:
            cell (dict): The cell metadata from the manifest

        Returns:
            int: Peak wavelength (nm) of the device which is used to assign test settings

        """
        wavelength = cell.get("wavelength") or cell.get("center_wavelength_nm") or cell.get("wavelength_nm") or None
        if wavelength is None:
            if "1560" in cell["device_id"]:
                wavelength = 1560
            elif "1550" in cell["device_id"]:
                wavelength = 1550
            elif "1035" in cell["device_id"]:
                wavelength = 1035
            elif "775" in cell["device_id"]:
                wavelength = 775
            else:
                wavelength = 1560
        else:
            wavelength = int(wavelength)

        return wavelength

    @staticmethod
    def get_resolution_for_device(device_id: str, device_type: str, wavelength: int) -> str:
        """Returns a formatted string of optical test settings given the name, type, and wavelength of the device

        Args:
            device_id (str): Name of the cell for the device
            device_type (str): Type of the device IF specific in the manifest
            wavelength (int): The center wavelength of the device

        Returns:
            str: Used to tie to the device to its optical test settings in the TRF

        """

        resolution = ""
        for item in ultrafine_device_assignments + veryfine_device_assignments + fine_device_assignments:
            if item in device_id.casefold() or item in device_type.casefold():
                if item in ultrafine_device_assignments:
                    if wavelength == 775 or wavelength == 1035:
                        return f"optical_{wavelength}_ultrafine'"
                    else:
                        return "optical_cband_ultrafine'"
                elif item in veryfine_device_assignments:
                    if wavelength == 775 or wavelength == 1035:
                        return f"optical_{wavelength}_veryfine'"
                    else:
                        return "optical_cband_veryfine'"
                elif item in fine_device_assignments:
                    if wavelength == 775 or wavelength == 1035:
                        return f"optical_{wavelength}_fine'"
                    else:
                        return "optical_cband_fine'"
        if "optical_" not in resolution:
            if wavelength == 775 or wavelength == 1035:
                return f"optical_{wavelength}_coarse'"
            else:
                return "optical_cband_coarse'"

    @staticmethod
    def get_home_device_from_mask(mask: models.Mask) -> (str, str, str):
        """Returns home device cell info if it has been assigned under the mask

        Args:
            mask (models.Mask): The parent mask for the home device

        Returns:
            str: The name of the home device from cell.name
            str: The GDS x-coordinate
            str: The GDS y-coordinate

        """

        if mask.home_device_id:
            device = (
                models.Device.query.filter(models.Device.id == mask.home_device_id)
                .enable_eagerloads(False)
                .options(load_only(models.Device.cell_id))
                .one()
            )
            cell = (
                models.Cell.query.filter(models.Cell.id == device.cell_id)
                .enable_eagerloads(False)
                .options(load_only(models.Cell.name))
                .one()
            )
            return cell.name, cell.meta["x"], cell.meta["y"]
        else:
            return "No default home device under mask", "--", "--"

    def make_device_sheet(self, device_groups: list[models.DeviceGroup]) -> pd.DataFrame:
        """Creates the dataframe for the device sheet of the runfile

        Every device of the listed device groups will be included in generation. If

        Args:
            device_groups (list[models.DeviceGroups]): A list of all the device groups for test

        Returns:
            pandas.DataFrame: A dataframe with the needed columns for a TRF

        """

        out = []
        for group in device_groups:
            for device in group.devices:
                for cell in self.cells:
                    if device.cell_id == cell.id:
                        out.append(self.make_device(cell.meta, group))
                        continue
        df = pd.DataFrame(out)
        df = df[COLUMN_ORDER]
        out_df = df.sort_values(by=["device_group_id", "device_mask_x_um", "device_mask_y_um"])
        return out_df

    def make_material_sheet(self) -> pd.DataFrame:
        """Creates the dataframe for the material sheet of the runfile

        Returns:
            pandas.Dataframe: A dataframe with the needed columns for a TRF

        """

        home_device = self.get_home_device_from_mask(self.mask)
        if self.is_wafer:
            material_out = [
                ("Product", self.project_name),
                ("process_step", "AAA000"),
                ("Test Request ID", None),
                ("Notes/Comments", None),
                ("mask_id", self.mask_id),
                ("home_device_id", home_device[0]),
                ("home_device_mask_x_um", home_device[1]),
                ("home_device_mask_y_um", home_device[2]),
                ("Run ID", None),
                ("Cassette", None),
                ("Lot ID", None),
                ("Slot", None),
                ("Wafer ID", None),
                ("Notch Angle (degrees)", get_notch_angle_from_mask(self.mask)),
                (
                    "Mask to DFT Delta Angle (degrees)",
                    get_dft_angle_from_mask(self.mask),
                ),
                ("Wafer Notes (optional)", None),
                ("notify", None),
            ]
        else:
            material_out = [
                ("Product", self.project_name),
                ("process_step", "AAA000"),
                ("Test Request ID", None),
                ("Notes/Comments", None),
                ("mask_id", self.mask_id),
                ("home_device_id", home_device[0]),
                ("home_device_mask_x_um", home_device[1]),
                ("home_device_mask_y_um", home_device[2]),
                ("Run ID", None),
                (
                    "Mask to DFT Delta Angle (degrees)",
                    get_dft_angle_from_mask(self.mask),
                ),
                ("Wafer Notes (optional)", None),
                ("notify", None),
            ]

        return pd.DataFrame(material_out).set_index(0)

    def make_runs_sheet(self) -> pd.DataFrame:
        """Creates the dataframe for the runs sheet of the runfile

        Returns:
            pandas.Dataframe: A dataframe with the needed columns for a TRF

        """

        if self.is_wafer:
            runs_out = [
                ("Device List", None, None, None),
                ("Temperature", "Slot", "Die", "Test? (Y/N)"),
            ]
        else:
            runs_out = [
                ("Device List", None, None, None, None, None),
                ("Temperature", "Site", "Die", "Test? (Y/N)", "Lot ID", "Wafer ID"),
            ]
        die_list_cleaned = clean_dies(self.die_list_dirty)
        for die in die_list_cleaned:
            runs_out.append((None, None, die, "Y"))
        return pd.DataFrame(runs_out)

    def write(self) -> io.BytesIO:
        """Writes the material, runs, device, and settings sheets into a single file and converts it to BytesIO"""

        with tempfile.TemporaryDirectory() as temp_directory:
            with open(os.path.join(temp_directory, "TestRequest.xlsx"), "w+b") as temp_file:
                with pd.ExcelWriter(temp_file) as writer:
                    self.material_sheet.to_excel(writer, sheet_name="Material", header=False)
                    self.runs_sheet.to_excel(writer, sheet_name="Runs", index=False, header=False)
                    if not isinstance(self.device_sheet, Worksheet):
                        self.device_sheet.to_excel(writer, sheet_name="Device List", index=False)
                    if not isinstance(self.setting_sheet, Worksheet):
                        self.setting_sheet.to_excel(writer, sheet_name="Default_Test_Settings", index=False)
                if self.standard_test_runfile:
                    overwrite_workbook_sheets(self.standard_test_runfile, temp_file)
            with open(os.path.join(temp_directory, "TestRequest.xlsx"), "r+b") as temp_read:
                return io.BytesIO(temp_read.read())


class Request:
    """Used for generating full TRF's from a given test request

    The class takes the request ID and uses either the standard test associated with it (and/or a custom
    list of devices) to generate a nearly working test runfile. The only piece of the finished runfile that
    cannot be automatically generated is the cassette/slot information as well as the site information for
    wafer and die testing, respectively.

    """

    def __init__(self, req_id: int):
        self.request = models.TestRequest.query.get_or_404(req_id)
        self.meta = self.request.meta["form_data"]
        self.test_type = self.meta["test_details"]["test_type"]
        self.mask_id = self.request.mask_id
        self.is_wafer = self.meta["test_type"].casefold() == "Wafer".casefold()
        if self.meta.get("dies"):
            self.selected_dies = self.get_selected_dies(self.meta["dies"].get("die_selection"))
            self.material_list = self.get_material_ids(self.meta["wafers"])
            self.lot_id = self.meta["material"]["lot_id"].strip()
        else:
            self.selected_dies = self.get_selected_dies(self.meta["material_details"].get("die_selection"))
            self.material_list = self.get_material_ids(self.meta["material_details"]["wafer_id"])
            self.lot_id = self.meta["material_details"]["lot_id"].strip()
        self.request_id = self.request.id
        self.device_groups = models.DeviceGroup.query.filter(models.DeviceGroup.mask_id == self.mask_id).all()
        self.request_device_groups = self.get_device_groups_from_request()
        standard_test = get_standard_test_from_request(self.request)
        if standard_test:
            self.standard_test_runfile = get_runfile_from_standard_test(standard_test)
            setting_sheet = get_runfile_sheet(self.standard_test_runfile, "Default_Test_Settings")
        else:
            self.standard_test_runfile = None
            setting_sheet = None
        self.template = Template(
            self.mask_id,
            device_groups=self.request_device_groups,
            is_wafer=self.is_wafer,
            is_optical_only=self.test_type == "Optical",
            is_electrical_only=self.test_type == "Electrical",
            device_sheet=get_runfile_sheet(self.standard_test_runfile, "Device List"),
            setting_sheet=setting_sheet,
            standard_test_runfile=self.standard_test_runfile,
        )
        self.material_sheet = self.update_material_sheet()
        self.runs_sheet = self.update_runs_sheet()
        if setting_sheet is not None:
            self.setting_sheet = setting_sheet
        else:
            self.setting_sheet = self.update_default_settings()

    def update_material_sheet(self) -> pd.DataFrame:
        """Updates the material tab of the TRF with wafer/die information

        Returns:
            pandas.DataFrame: Adds test request id, run name, lot information, wafer information, cassette, and slot

        """
        self.template.material_sheet.iloc[self.template.material_sheet.index.get_loc("process_step"), 0] = "AAA000"
        self.template.material_sheet.iloc[self.template.material_sheet.index.get_loc("Test Request ID"), 0] = self.request_id
        if self.meta.get("run_name"):
            self.template.material_sheet.iloc[self.template.material_sheet.index.get_loc("Run ID"), 0] = self.meta.get("run_name")
        else:
            run_id_string = f"{self.template.mask.name}_{self.test_type}"
            if self.meta.get("material_details", {}).get("lot_description"):
                run_id_string += f"_{self.meta.get('material_details').get('lot_description')}"
                run_id_string += f"_Request_{self.request_id}"
            else:
                run_id_string += f"_Request_{self.request_id}"
            self.template.material_sheet.iloc[self.template.material_sheet.index.get_loc("Run ID"), 0] = run_id_string
        if self.is_wafer:
            self.template.material_sheet.drop(index="Cassette")
            self.template.material_sheet.drop(index="Lot ID")
            self.template.material_sheet.drop(index="Slot")
            self.template.material_sheet.drop(index="Wafer ID")
            self.template.material_sheet.drop(index="Notch Angle (degrees)")
            self.template.material_sheet.drop(index="Mask to DFT Delta Angle (degrees)")

            for index, wafer in enumerate(self.material_list):
                self.template.material_sheet.at["Cassette", index + 1] = 1
                self.template.material_sheet.at["Lot ID", index + 1] = self.lot_id
                self.template.material_sheet.at["Slot", index + 1] = index + 1
                self.template.material_sheet.at["Wafer ID", index + 1] = wafer
                self.template.material_sheet.at["Notch Angle (degrees)", index + 1] = get_notch_angle_from_mask(self.template.mask)
                self.template.material_sheet.at["Mask to DFT Delta Angle (degrees)", index + 1] = get_dft_angle_from_mask(
                    self.template.mask
                )
        return self.template.material_sheet

    def update_runs_sheet(self) -> pd.DataFrame:
        """Updates the runs tab of the TRF with die selection

        Returns:
            pandas.DataFrame: Adds temperature, slots, sites, and selections from test request

        """

        out_df = self.template.runs_sheet.copy()
        for die in self.template.runs_sheet[2][2:]:
            index = self.template.runs_sheet.index[self.template.runs_sheet[2] == die]
            if self.selected_dies:
                if die in clean_selected_dies(self.selected_dies):
                    out_df[3][index] = "Y"
                else:
                    out_df[3][index] = "N"
        for i in range(len(self.material_list) - 1):
            out_df = pd.concat([out_df, out_df.iloc[2 : len(self.template.die_list_dirty) + 2]])
        if not self.is_wafer:
            try:
                temp = self.meta.get("test_details").get("preset_temperatures")[0]
            except IndexError:
                try:
                    temp = self.meta.get("test_details").get("custom_temperatures").split(",")[0]
                except AttributeError:
                    temp = 300
            if self.selected_dies:
                out_df = out_df[
                    out_df[2].isin(clean_selected_dies(self.selected_dies)) | (out_df[2] == "Die") | (out_df[2].isnull())
                ].reset_index(drop=True)
                for i, wafer in enumerate(self.material_list):
                    out_df[0][2 + (i * len(self.selected_dies))] = temp
                    out_df[1][2 + (i * len(self.selected_dies))] = i + 1
                    out_df[4][2 + (i * len(self.selected_dies))] = self.lot_id
                    out_df[5][2 + (i * len(self.selected_dies))] = wafer
        else:
            out_df.reset_index(drop=True, inplace=True)
            for i in range(len(self.material_list)):
                out_df[0][2 + (i * len(self.template.die_list_dirty))] = 300
                out_df[1][2 + (i * len(self.template.die_list_dirty))] = i + 1
        return out_df

    def update_default_settings(self) -> pd.DataFrame:
        """Updates the default settings tab of the TRF with additional settings

        Returns:
            pandas.DataFrame: Adds any additional test settings associated with the test request device groups

        """

        out_dfs = []
        for group in self.device_groups:
            if group.test_setting:
                test_setting = []
                for index, item in enumerate(group.test_setting.test_setting):
                    value_pair = group.test_setting.test_setting[item]
                    if index == 0:
                        temp = [
                            group.test_setting.name,
                            item,
                            value_pair["value"],
                            value_pair["units"],
                        ]
                    else:
                        temp = [None, item, value_pair["value"], value_pair["units"]]
                    test_setting.append(temp)
                if test_setting:
                    out_dfs.append(
                        pd.DataFrame(
                            np.array(test_setting),
                            columns=["Group Name", "Key", "Parameter", "Units"],
                        )
                    )
        return add_settings_to_config_defaults(out_dfs)

    def write(self) -> None:
        """Writes the material, runs, device, and settings sheets into a single file and stores it in S3"""

        with tempfile.TemporaryDirectory() as temp_directory:
            with open(os.path.join(temp_directory, "TestRequest.xlsx"), "w+b") as temp_file:
                with pd.ExcelWriter(temp_file) as writer:
                    self.material_sheet.to_excel(writer, sheet_name="Material", header=False)
                    self.runs_sheet.to_excel(writer, sheet_name="Runs", index=False, header=False)
                    if not isinstance(self.template.device_sheet, Worksheet):
                        self.template.device_sheet.to_excel(writer, sheet_name="Device List", index=False)
                    if not isinstance(self.setting_sheet, Worksheet):
                        self.setting_sheet.to_excel(writer, sheet_name="Default_Test_Settings", index=False)
                if self.standard_test_runfile:
                    overwrite_workbook_sheets(self.standard_test_runfile, temp_file)
            with open(os.path.join(temp_directory, "TestRequest.xlsx"), "r+b") as temp_read:
                runfile = io.BytesIO(temp_read.read())
                store_request_runfile(self.request, runfile)
                runfile.seek(0)
                self.request.has_runfile = True
                models.db.session.add(self.request)
                models.db.session.commit()
                return runfile

    @staticmethod
    def get_selected_dies(dirty_die_selection: str) -> list[list[str]]:
        """Converts the die selection from the test request meta into TRF format

        Args:
            dirty_die_selection (str): models.TestRequest.meta["dies"].get("die_selection")

        Returns:
            list[list[str]]: [["die_x", "die_y", "Y/N"]] based on the selection in the input

        """

        selected_dies = []
        for val in json.loads(dirty_die_selection)["value"]:
            if val["selected"]:
                selected_dies.append([f"({val['x']},{val['y']})", "Y"])
            else:
                selected_dies.append([f"({val['x']},{val['y']})", "N"])
        return selected_dies

    @staticmethod
    def get_material_ids(wafer_info: Union[str, dict]) -> list[str]:
        """Gets a list of wafer/die ids from the test request

        Args:
            wafer_info (Union[str, dict]): comma-separated string or dictionary depending on the test request version

        Returns:
            list[str]: A list of wafer ids that are listed under the mask

        """

        out_ids = []
        if isinstance(wafer_info, str):
            out_ids = [wid.strip() for wid in wafer_info.split(",")]
        else:
            for wafer in wafer_info["wafers"]:
                out_ids.append(wafer["wafer_id"])
        return out_ids

    def get_device_groups_from_request(self) -> Union[list[models.DeviceGroup], None]:
        """Gets all the device groups listed under both standard tests and custom device groups in the test request

        Returns:
            Union[list[models.DeviceGroup], None]: None will cause the generator to make ALL devices under mask

        """

        if not self.request.standard_tests and not self.meta.get("test_details", {}).get("custom_device_list"):
            return None

        device_group_ids = []

        if self.request.standard_tests:
            standard_test = get_standard_test_from_request(self.request)
            if standard_test and standard_test.device_groups:
                for group in standard_test.device_groups:
                    device_group_ids.append(group.id)

        if self.meta["test_details"]["custom_device_list"] is not None:
            custom_tests = [int(re.sub("[^0-9]", "", name.split("#")[1])) for name in self.meta["test_details"]["custom_device_list"]]
            for group_id in custom_tests:
                if int(group_id) not in device_group_ids:
                    device_group_ids.append(int(group_id))
        out_device_groups = []
        for group in self.device_groups:
            if group.id in device_group_ids:
                out_device_groups.append(group)
        return out_device_groups


def clean_dies(dirty_dies: list[dict]) -> list[str]:
    """Takes the wafer dies json under testsites and reformats and reorders based on squared magnitude of die coordinates"""
    out_dies = []
    magnitude_ordered_dirty_dies = sorted(dirty_dies, key=lambda die: die["x"] ** 2 + die["y"] ** 2)
    for die in magnitude_ordered_dirty_dies:
        die_clean = f"({die['x']},{die['y']})"
        out_dies.append(die_clean)
    return out_dies


def clean_selected_dies(selected_dies: list[list[str]]) -> list[str]:
    """Removing the 'Y' from selected dies, so it is easier to check if a die is selected"""
    out = []
    for die in selected_dies:
        out.append(die[0])
    return out


def get_dft_angle_from_mask(mask: models.Mask) -> Union[str, int]:
    """Returns DFT angle if it has been recorded under the mask

    Args:
        mask (models.Mask): The parent mask for the home device

    Returns:
        str: Value of the rotation in degrees in [0, 90, 180, 270] only

    """

    if mask.mask_to_dft_rotation in [0, 90, 180, 270]:
        return mask.mask_to_dft_rotation
    elif mask.notch_angle_rotation is not None:
        return "Mask has invalid DFT angle"
    else:
        return "No default DFT angle under mask"


def get_notch_angle_from_mask(mask: models.Mask) -> Union[str, int]:
    """Returns notch angle if it has been recorded under the mask

    Args:
        mask (models.Mask): The parent mask for the home device

    Returns:
        str: Value of the rotation in degrees in [0, 90, 180, 270] only

    """

    if mask.notch_angle_rotation in [0, 90, 180, 270]:
        return mask.notch_angle_rotation
    elif mask.notch_angle_rotation is not None:
        return "Mask has invalid notch rotation"
    else:
        return "No default notch angle under mask"


def get_standard_test_from_request(test_request: models.TestRequest) -> models.StandardTest | None:
    if test_request.standard_tests:
        return test_request.standard_tests[0]


def get_runfile_from_standard_test(standard_test: models.StandardTest) -> pd.DataFrame | None:
    standard_test_runfile_query = models.StandardTestRunFile.query.join(models.StandardTest).filter(
        models.StandardTest.id == standard_test.id
    )
    standard_test_runfile = standard_test_runfile_query.filter(models.StandardTestRunFile.is_por.is_(True)).one_or_none()
    if not standard_test_runfile:
        runfile_count = standard_test_runfile_query.count()
        if runfile_count == 1:
            standard_test_runfile = standard_test_runfile_query.one_or_none()
    if standard_test_runfile:
        file_ = get_runfile_file(standard_test, standard_test_runfile)
        return load_workbook(io.BytesIO(file_.read()))


def get_runfile_sheet(standard_test_runfile: ExcelFile, sheet_name: str) -> pd.DataFrame | None:
    if standard_test_runfile:
        try:
            return standard_test_runfile[sheet_name]
        except KeyError:
            return None


def overwrite_workbook_sheets(source_workbook: Workbook, target_workbook_file: io.BytesIO):
    target_workbook = load_workbook(target_workbook_file)

    for sheet_name in source_workbook.sheetnames:
        if sheet_name not in IGNORED_SHEETS_FOR_POR_STANDARD_TESTS:
            if sheet_name in target_workbook.sheetnames:
                del target_workbook[sheet_name]

            target_sheet = target_workbook.create_sheet(title=sheet_name)
            source_sheet = source_workbook[sheet_name]

            for row in source_sheet.iter_rows():
                for source_cell in row:
                    target_cell = target_sheet[source_cell.coordinate]
                    target_cell.value = source_cell.value
                    copy_cell_attributes(source_cell, target_cell)
            copy_sheet_images(source_sheet, target_sheet)
        elif sheet_name == "Material":
            try:
                source_sheet = source_workbook[sheet_name]
                target_sheet = target_workbook[sheet_name]
                for source_row in source_sheet.iter_rows(min_row=1, max_col=source_sheet.max_column, values_only=True):
                    if source_row[0] in INHERITED_MATERIAL_SHEET_HEADERS:
                        field_name = source_row[0]
                        if source_row[1] not in IGNORED_PLACEHOLDER_KEYWORDS:
                            source_value = source_row[1]
                        for target_row in target_sheet.iter_rows(min_row=1, max_col=target_sheet.max_column):
                            if target_row[0].value == field_name:
                                if target_row[0].value in EXPANDED_MATERIAL_SHEET_FIELDS:
                                    for cell in target_row[1:]:
                                        cell.value = source_value
                                else:
                                    target_row[1].value = source_value
            except Exception:
                pass
    target_workbook.save(target_workbook_file)
