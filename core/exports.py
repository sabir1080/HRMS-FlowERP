import re
from datetime import date, datetime
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone
from django.utils.text import slugify
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def _plain(value):
    if isinstance(value, dict):
        value = value.get("text", "")
    if value is None:
        return ""
    if isinstance(value, datetime):
        return timezone.localtime(value).replace(tzinfo=None) if timezone.is_aware(value) else value
    if isinstance(value, (date, int, float)):
        return value
    return str(value)


def xlsx_response(title, columns, rows, subtitle="", summary=None):
    from .models import SiteSetting

    site = SiteSetting.get()
    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\\/*?:\[\]]", "-", title)[:31] or "Report"
    ncols = max(len(columns), 1)
    thin = Side(style="thin", color="D0D7E2")

    ws.append([f"{site.full_name} — {title}"])
    ws.cell(1, 1).font = Font(bold=True, size=14, color="0B1F44")
    ws.append([subtitle or f"Generated: {timezone.localtime():%d-%m-%Y %H:%M}"])
    ws.cell(2, 1).font = Font(italic=True, color="5B6B85")
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
    ws.append([])

    ws.append([str(c) for c in columns])
    header_row = ws.max_row
    for i in range(1, ncols + 1):
        c = ws.cell(header_row, i)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1E3A8A")
        c.alignment = Alignment(vertical="center", wrap_text=True)
        c.border = Border(top=thin, bottom=thin, left=thin, right=thin)

    widths = [len(str(c)) + 2 for c in columns]
    for row in rows:
        values = [_plain(v) for v in row]
        ws.append(values)
        r = ws.max_row
        for i, v in enumerate(values, 1):
            cell = ws.cell(r, i)
            cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
            if isinstance(v, date):
                cell.number_format = "DD-MM-YYYY"
            if i <= len(widths):
                widths[i - 1] = min(max(widths[i - 1], len(str(v)) + 2), 50)

    if summary:
        ws.append([])
        for label, value in summary:
            ws.append([label, _plain(value)])
            ws.cell(ws.max_row, 1).font = Font(bold=True)

    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(w, 6)
    ws.freeze_panes = ws.cell(header_row + 1, 1)

    buf = BytesIO()
    wb.save(buf)
    name = f"{slugify(title) or 'report'}-{timezone.localdate():%Y%m%d}.xlsx"
    resp = HttpResponse(buf.getvalue(),
                        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{name}"'
    return resp
