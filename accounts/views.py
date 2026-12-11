from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.models import AuditLog

from core.permissions import action_required

from .forms import FirstSetupForm, LoginForm, UserForm
from .models import User


class LoginView(auth_views.LoginView):
    template_name = "registration/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def dispatch(self, request, *args, **kwargs):
        if needs_first_setup():
            return redirect("first_setup")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        # Django's LoginView puts its own "site" in the context; keep ours (organisation name etc.).
        from core.models import SiteSetting

        ctx = super().get_context_data(**kwargs)
        ctx["site"] = SiteSetting.get()
        return ctx


@action_required("settings")
def user_list(request):
    users = User.objects.all().order_by("-is_active", "role", "username")
    return render(request, "accounts/user_list.html", {"users": users, "page_title": "Users & Roles"})


@action_required("settings")
def user_form(request, pk=None):
    instance = get_object_or_404(User, pk=pk) if pk else None
    form = UserForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        if instance == request.user and not request.user.is_superuser and (
            not form.cleaned_data["is_active"] or form.cleaned_data["role"] != User.Role.SUPERADMIN
        ):
            form.add_error("role", "Aap apna Super Admin role ya account khud band nahi kar sakte.")
            return render(request, "accounts/user_form.html", {
                "form": form, "object": instance, "page_title": "Edit User"})
        user = form.save()
        if user == request.user and form.cleaned_data.get("password1"):
            from django.contrib.auth import update_session_auth_hash
            update_session_auth_hash(request, user)
        messages.success(request, f"User '{user.username}' save ho gaya.")
        return redirect("user_list")
    return render(request, "accounts/user_form.html", {
        "form": form, "object": instance,
        "page_title": "Edit User" if instance else "New User",
    })


@require_POST
@action_required("settings")
def user_delete(request, pk):
    """Delete a user who never did anything; a user with history is disabled instead (can be re-enabled)."""
    user = get_object_or_404(User, pk=pk)
    if user == request.user:
        messages.error(request, "Aap apna account khud delete nahi kar sakte.")
        return redirect("user_list")
    if user.is_superuser and not request.user.is_superuser:
        messages.error(request, "Is account ko sirf system owner hata sakta hai.")
        return redirect("user_list")
    from core.usage import blocked_message, linked_records

    links = linked_records(user)
    if user.last_login:
        links.insert(0, "login history")
    n_audit = AuditLog.objects.filter(user=user).count()
    if n_audit:
        links.append(f"{n_audit} audit log entries")
    if links:
        messages.error(request, blocked_message(
            user.username, links, "Agar is user ko rokna hai to Edit karke 'Active' ka tick hata dein (Disable)."))
    else:
        name = user.username
        user.delete()
        messages.success(request, f"User '{name}' delete ho gaya.")
    return redirect("user_list")


def needs_first_setup():
    from django.db.models import Q

    return not User.objects.filter(Q(is_superuser=True) | Q(role=User.Role.SUPERADMIN)).exists()


def first_setup(request):
    """Fresh install: create the first Super Admin from the browser. Closed once one exists."""
    from django.contrib.auth import login

    if not needs_first_setup():
        return redirect("login")
    form = FirstSetupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, f"Khush aamdeed! Super Admin '{user.username}' ban gaya. "
                                  "Ab Administration -> Organisation mein daftar ka naam check kar lein.")
        return redirect("dashboard")
    return render(request, "accounts/first_setup.html", {"form": form, "page_title": "Pehli dafa setup"})
