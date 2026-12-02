from datetime import date

from django.http import Http404
from django.shortcuts import render
from django.utils import timezone

from core import audit
from core.exports import xlsx_response
from core.features import request_features
from core.permissions import action_required, can

from .forms import ReportFilterForm
from .registry import GROUP_ORDER, REPORTS


def _available(request):
    enabled = request_features(request)
    return [r for r in REPORTS.values()
            if f"report_{r.key}" in enabled and (r.module in enabled) and can(request.user, r.action)]


@action_required("view")
def report_index(request):
    reports = _available(request)
    groups = {}
    for r in sorted(reports, key=lambda r: r.order):
        groups.setdefault(r.group, []).append(r)
    ordered = sorted(groups.items(), key=lambda g: GROUP_ORDER.index(g[0]) if g[0] in GROUP_ORDER else 99)
    return render(request, "reports/index.html", {"groups": ordered, "count": len(reports),
                                                  "page_title": "Reports"})


DEFAULTS = {
    "on_date": lambda: timezone.localdate(),
    "date_from": lambda: timezone.localdate().replace(day=1),
    "date_to": lambda: timezone.localdate(),
    "year": lambda: timezone.localdate().year,
}


@action_required("view")
def report_view(request, key):
    rep = REPORTS.get(key)
    if rep is None or rep not in _available(request):
        raise Http404

    initial = {k: DEFAULTS[k]() for k in rep.filters if k in DEFAULTS}
    data = request.GET.copy()
    for k, v in initial.items():
        if not data.get(k):
            data[k] = v.isoformat() if isinstance(v, date) else str(v)
    form = ReportFilterForm(data, visible=rep.filters)
    f = form.cleaned_data if form.is_valid() else {k: initial.get(k) for k in rep.filters}
    if f.get("date_from") and f.get("date_to") and f["date_from"] > f["date_to"]:
        f["date_from"], f["date_to"] = f["date_to"], f["date_from"]

    result = rep.func(request, f)

    if request.GET.get("export") == "xlsx" and "excel_export" in request_features(request):
        audit.log("export", None, description=f"Report exported: {rep.title}")
        rows = list(result.rows)
        if result.total_row:
            rows.append(result.total_row)
        return xlsx_response(rep.title, result.columns, rows, subtitle=result.subtitle, summary=result.summary)

    params = request.GET.copy()
    params.pop("export", None)
    return render(request, "reports/report.html", {
        "rep": rep, "form": form, "result": result, "page_title": rep.title,
        "querystring": params.urlencode(), "generated": timezone.localtime(),
        "print_mode": request.GET.get("print") == "1",
    })
