"""Administration -> Doosre Computers: which office computers may open HRMS (Super Admin only)."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import system
from .forms import AllowedComputerForm
from .models import AllowedComputer, SiteSetting
from .permissions import action_required


def _site():
    s = SiteSetting.get()
    return SiteSetting.objects.get(pk=s.pk)


@action_required("settings")
def computers(request):
    edit = get_object_or_404(AllowedComputer, pk=request.GET["edit"]) if request.GET.get("edit") else None
    form = AllowedComputerForm(request.POST or None, instance=edit)
    if request.method == "POST" and form.is_valid():
        c = form.save()
        messages.success(request, f"'{c.name}' ({c.ip}) save ho gaya."
                         + (" Firewall bhi update kar dein (neeche button)." if system.is_windows() else ""))
        return redirect("computers")
    site = SiteSetting.get()
    port = system.server_port()
    active_ips = list(AllowedComputer.objects.filter(is_active=True).values_list("ip", flat=True))
    return render(request, "core/computers.html", {
        "page_title": "Doosre Computers",
        "form": form, "edit": edit,
        "items": AllowedComputer.objects.all(),
        "enabled": site.remote_access,
        "bound": system.listening_on_network(),
        "launcher": system.under_launcher(),
        "addresses": [f"http://{ip}:{port}" for ip in system.this_computer_ips()],
        "windows": system.is_windows(),
        "firewall": system.firewall_rule_exists(),
        "active_count": len(active_ips),
    })


@require_POST
@action_required("settings")
def computers_toggle(request):
    site = _site()
    site.remote_access = request.POST.get("on") == "1"
    site.save()
    if site.remote_access and not AllowedComputer.objects.filter(is_active=True).exists():
        messages.warning(request, "Switch on ho gaya, magar list mein koi computer nahi. Pehle computer add karein.")
    if system.under_launcher() and site.remote_access != system.listening_on_network():
        from .views_system import _restarting

        text = ("List wale computers ab HRMS khol sakenge." if site.remote_access
                else "Ab HRMS sirf isi computer par khulega.")
        return _restarting(request, "HRMS restart ho raha hai", text + " Kuch second intezar karein.",
                           back="computers")
    if not system.under_launcher():
        messages.info(request, "Setting save ho gayi. Asar ke liye HRMS ko Desktop icon se dobara chalayein.")
    return redirect("computers")


@require_POST
@action_required("settings")
def computers_delete(request, pk):
    c = get_object_or_404(AllowedComputer, pk=pk)
    name = str(c)
    c.delete()
    messages.success(request, f"{name} list se hata diya gaya. Firewall bhi update kar dein.")
    return redirect("computers")


@require_POST
@action_required("settings")
def computers_firewall(request):
    site = SiteSetting.get()
    ips = list(AllowedComputer.objects.filter(is_active=True).values_list("ip", flat=True)) if site.remote_access else []
    ok, msg = system.apply_firewall(ips, system.server_port())
    (messages.success if ok else messages.error)(request, msg)
    return redirect("computers")
