"""
Module registry — the plug-in backbone of the system.

Every app (employees, reports, and later leaves / attendance / payroll) declares
in its AppConfig.ready():
  * the features it offers  -> register_feature()   (Super Admin can switch on/off)
  * its sidebar menu items  -> register_nav()
  * its reports             -> reports.registry.register_report()

A new module therefore needs no change in existing code: add the app to
INSTALLED_APPS, run migrate, and its switches appear on the Feature Control page.
"""
from dataclasses import dataclass, field


@dataclass
class Feature:
    key: str
    name: str
    group: str = "feature"          # module | feature | report
    description: str = ""
    default: bool = True
    order: int = 100
    planned: bool = False           # a module that is planned but not installed yet


@dataclass
class NavItem:
    key: str                        # feature key that must be ON for the item to show
    label: str
    url_name: str
    icon: str = "dot"
    order: int = 100
    section: str = "Main"
    action: str = "view"            # permission needed (see core.permissions)
    match: str = ""                 # url path prefix used for the active state


FEATURES: dict[str, Feature] = {}
NAV_ITEMS: list[NavItem] = []
INSTALLED_MODULES: set[str] = set()

NAV_SECTIONS = ["Main", "Modules", "Reports", "Administration"]


def register_feature(key, name, group="feature", description="", default=True, order=100, planned=False):
    # A real module registering itself replaces any "planned" placeholder.
    FEATURES[key] = Feature(key, name, group, description, default, order, planned)
    if group == "module" and not planned:
        INSTALLED_MODULES.add(key)
    return FEATURES[key]


def register_planned_module(key, name, description, order):
    if key in FEATURES:
        return
    FEATURES[key] = Feature(key, name, "module", description, False, order, planned=True)


@dataclass
class DashboardProvider:
    key: str                        # feature key that must be ON
    func: object                    # func(request) -> {"kpis": [...], "panels": [...]}
    order: int = 100


DASHBOARD_PROVIDERS: list[DashboardProvider] = []


def register_dashboard(key, func, order=100):
    """
    A module contributes KPI tiles and panels to the dashboard.
    kpis:   [{"label", "value", "hint", "icon", "url", "tone"}]
    panels: [{"template", "context", "width": "half"|"full", "order"}]
    """
    DASHBOARD_PROVIDERS[:] = [p for p in DASHBOARD_PROVIDERS if p.func is not func]
    DASHBOARD_PROVIDERS.append(DashboardProvider(key, func, order))
    DASHBOARD_PROVIDERS.sort(key=lambda p: p.order)


@dataclass
class ProfileTab:
    key: str                        # feature key that must be ON
    tab_id: str
    label: str
    icon: str
    template: str
    func: object                    # func(request, employee) -> context dict (may include "count")
    order: int = 100


PROFILE_TABS: list[ProfileTab] = []


def register_profile_tab(key, tab_id, label, icon, template, func, order=100):
    """A module adds its own tab on the employee profile page (e.g. Leave, Attendance, Payroll)."""
    PROFILE_TABS[:] = [t for t in PROFILE_TABS if t.tab_id != tab_id]
    PROFILE_TABS.append(ProfileTab(key, tab_id, label, icon, template, func, order))
    PROFILE_TABS.sort(key=lambda t: t.order)


def register_nav(key, label, url_name, icon="dot", order=100, section="Main", action="view", match=""):
    NAV_ITEMS[:] = [n for n in NAV_ITEMS if not (n.url_name == url_name)]
    NAV_ITEMS.append(NavItem(key, label, url_name, icon, order, section, action, match))
    NAV_ITEMS.sort(key=lambda n: n.order)
