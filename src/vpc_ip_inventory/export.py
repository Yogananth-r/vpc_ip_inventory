"""Write report tables to CSV or Excel files."""

import csv
import os

EXCEL_MAX_ROWS = 1_048_576


def safe(value):
    """Stop text such as ENI descriptions from running as spreadsheet formulas."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def clean(row, columns):
    return [safe(row.get(column, "")) for column in columns]


def write_csv(file, columns, rows):
    writer = csv.writer(file)
    writer.writerow(columns)
    writer.writerows(clean(row, columns) for row in rows)


def write_csv_file(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as file:
        write_csv(file, columns, rows)


def write_xlsx(path, sheets):
    """Write [(title, columns, rows), ...] as one workbook."""
    try:
        from openpyxl import Workbook
        from openpyxl.utils import get_column_letter
    except ImportError:
        raise ValueError(
            "Excel output needs openpyxl (pip install openpyxl), "
            "or use a .csv file name instead."
        ) from None

    for title, _, rows in sheets:
        if len(rows) >= EXCEL_MAX_ROWS:
            raise ValueError(f"'{title}' has too many rows for Excel. Use .csv.")

    workbook = Workbook(write_only=True)
    for title, columns, rows in sheets:
        sheet = workbook.create_sheet(title)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{len(rows) + 1}"
        for index, column in enumerate(columns, start=1):
            longest = max(
                [len(column)] + [len(str(row.get(column, ""))) for row in rows]
            )
            sheet.column_dimensions[get_column_letter(index)].width = min(longest, 60) + 2
        sheet.append(columns)
        for row in rows:
            sheet.append(clean(row, columns))
    workbook.save(path)


def extension(path):
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".csv", ".xlsx"):
        raise ValueError("Output file name must end in .csv or .xlsx")
    return ext
