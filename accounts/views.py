from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST


def _next_url(request, default="home"):
    target = request.POST.get("next") or request.GET.get("next")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return target
    return default


def registerPage(request):
    if request.user.is_authenticated:
        return redirect("home")
    # UserCreationForm applies the password rules in settings.AUTH_PASSWORD_VALIDATORS.
    form = UserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f"Welcome to Soul Trend, {user.username}! Your account is ready.")
        return redirect(_next_url(request))
    return render(request, "accounts/register.html", {"form": form, "next": request.GET.get("next", "")})


def loginPage(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        messages.success(request, f"Welcome back, {form.get_user().username}!")
        return redirect(_next_url(request))
    return render(request, "accounts/login.html", {"form": form, "next": request.GET.get("next", "")})


@require_POST
def logoutUser(request):
    logout(request)
    messages.success(request, "You have been logged out.")
    return redirect("home")
