from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .forms import RegisterForm, RoleForm
from .models import Profile
from .utils import role_required


def register(request):
    if request.user.is_authenticated:
        return redirect("tickets:dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Тіркелу сәтті өтті! Енді өтінім жібере аласыз.")
        return redirect("tickets:dashboard")
    return render(request, "accounts/register.html", {"form": form})


@role_required(Profile.Role.MANAGER)
def user_list(request):
    """Басшы пайдаланушылар мен рөлдерді басқарады."""
    users = User.objects.select_related("profile", "profile__department").order_by("username")
    q = request.GET.get("q", "").strip()
    if q:
        users = users.filter(
            Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
        )
    return render(request, "accounts/user_list.html", {"users": users, "q": q})


@role_required(Profile.Role.MANAGER)
def user_role_edit(request, pk):
    target = get_object_or_404(User, pk=pk)
    form = RoleForm(request.POST or None, instance=target.profile)
    if request.method == "POST" and form.is_valid():
        if target == request.user and form.cleaned_data["role"] != Profile.Role.MANAGER:
            messages.error(request, "Өз басшы рөліңізді алып тастай алмайсыз.")
        else:
            form.save()
            messages.success(request, f"{target.username} рөлі жаңартылды.")
            return redirect("accounts:user_list")
    return render(request, "accounts/user_role_edit.html", {"form": form, "target": target})
