from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from .models import Profile


def get_role(user):
    """Пайдаланушының рөлін қайтарады (профиль жоқ болса - қызметкер)."""
    if not user.is_authenticated:
        return None
    profile = getattr(user, "profile", None)
    if profile is None:
        profile, _ = Profile.objects.get_or_create(user=user)
    return profile.role


def is_it_staff(user):
    return get_role(user) in (Profile.Role.SPECIALIST, Profile.Role.MANAGER)


def is_manager(user):
    return get_role(user) == Profile.Role.MANAGER


def role_required(*roles):
    """Сервер жағында рөлді тексеретін декоратор.

    Мысалы: @role_required("specialist", "manager")
    Рұқсат жоқ болса 403 қатесі қайтарылады.
    """

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapper(request, *args, **kwargs):
            if get_role(request.user) not in roles:
                raise PermissionDenied("Рөл рұқсаты жоқ")
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator
