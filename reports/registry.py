"""
Report registry. Any module registers its reports here:

    @report("arrivals", "Arrivals Register", group="Posting / Transfer",
            filters=["date_from", "date_to"], description="...")
    def arrivals(request, f):
        return Result(columns=[...], rows=[...])

Each report automatically gets: a feature switch (report_<key>), a filter bar,
Excel export, print/PDF view, and a card on the Reports page.
"""
from dataclasses import dataclass, field


@dataclass
class Result:
    columns: list
    rows: list
    summary: list = field(default_factory=list)      # [(label, value)]
    note: str = ""
    subtitle: str = ""
    numeric_cols: tuple = ()                          # indexes right-aligned
    total_row: list | None = None


@dataclass
class ReportDef:
    key: str
    title: str
    group: str
    func: object
    filters: list
    description: str = ""
    icon: str = "file"
    order: int = 100
    module: str = "employees"                         # module feature that must be ON
    action: str = "view"


REPORTS: dict[str, ReportDef] = {}
EXTRA_FILTERS: dict = {}        # name -> callable() returning a django.forms.Field


def register_filter(name, field_factory):
    """Modules add their own report filters, e.g. register_filter("leave_type", lambda: ModelChoiceField(...))."""
    EXTRA_FILTERS[name] = field_factory
GROUP_ORDER = ["Strength / Nafri", "Employee", "Posting / Transfer", "Leave", "Attendance", "Payroll", "System"]


def link(text, url):
    return {"text": "" if text is None else str(text), "url": url}


def badge(text, tone="neutral"):
    return {"text": "" if text is None else str(text), "badge": tone}


def report(key, title, group, filters=(), description="", icon="file", order=100, module="employees",
           action="view"):
    def decorator(func):
        from core.registry import register_feature

        REPORTS[key] = ReportDef(key, title, group, func, list(filters), description, icon, order, module, action)
        register_feature(f"report_{key}", title, "report", description, order=order)
        return func
    return decorator
