import io
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable

from openpyxl.cell import Cell
from openpyxl.drawing.image import Image
from openpyxl.reader.excel import load_workbook
from openpyxl.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet


def open_workbook(file_path: Path) -> Workbook:
    return load_workbook(filename=file_path)


def write_columns(sheet: Worksheet, data: list[list[Any]], start_row, start_column):
    transposed_data = [list(i) for i in zip(*data)]
    write_rows(sheet, transposed_data, start_row, start_column)


def write_rows(
    sheet: Worksheet, data: Iterable[Iterable[Any]], start_row, start_column
):
    for row_index, row_data in enumerate(data):
        row = start_row + row_index

        for column_index, cell_data in enumerate(row_data):
            column = start_column + column_index

            sheet[row][column].value = cell_data


def write_table(
    sheet: Worksheet, table_name: str, table_data: Iterable[dict[str, Any]]
):
    table = sheet.tables[table_name]
    first_cell = sheet[table.ref.split(":")[0]]

    column_indexes = {
        header: i + first_cell.column - 1 for i, header in enumerate(table.column_names)
    }
    first_data_row = first_cell.row + table.headerRowCount

    for i, row_data in enumerate(table_data):
        for header, cell_data in row_data.items():
            row = first_data_row + i

            if header in column_indexes:
                column = column_indexes[header]
                sheet[row][column].value = cell_data


def write_link(cell: Cell, text: str, link: str):
    cell.value = text
    cell.hyperlink = link
    cell.style = "Hyperlink"


def get_byte_stream(workbook: Workbook) -> io.BytesIO:
    with tempfile.TemporaryDirectory() as temp_directory:
        with open(os.path.join(temp_directory, "TestRequest.xlsx"), "w+b") as temp_file:
            workbook.save(temp_file.name)
            return io.BytesIO(temp_file.read())


def copy_cell_attributes(source_cell: Cell, target_cell: Cell):
    if source_cell.alignment:
        target_cell.alignment = source_cell.alignment.copy()
    if source_cell.border:
        target_cell.border = source_cell.border.copy()
    if source_cell.fill:
        target_cell.fill = source_cell.fill.copy()
    if source_cell.font:
        target_cell.font = source_cell.font.copy()
    if source_cell.number_format:
        target_cell.number_format = source_cell.number_format
    if source_cell.protection:
        target_cell.protection = source_cell.protection.copy()


def copy_sheet_images(source_sheet: Worksheet, target_sheet: Worksheet):
    for image in source_sheet._images:
        img_copy = Image(image.ref)
        img_copy.anchor = image.anchor
        target_sheet.add_image(img_copy)
