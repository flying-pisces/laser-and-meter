def get_data_from_region(sheet, expected_data, start_row, start_column):
    actual_data = []

    for row_index, row_data in enumerate(expected_data):
        actual_row = []

        for column_index, cell_data in enumerate(row_data):
            actual_row.append(
                sheet.cell(start_row + row_index, start_column + column_index).value
            )

        actual_data.append(actual_row)

    return actual_data
