from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.shortcuts import get_object_or_404, redirect, render

from core.permissions import action_required

from .forms import LoginForm, UserForm
from .models import User


class LoginView(auth_views.LoginView):
    template_name = "registration/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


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
