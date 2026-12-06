from .utils import get_role


def role(request):
    """Шаблондарда рөлге қарай мәзірді көрсету үшін.
    ЕСКЕРТУ: бұл тек интерфейс үшін, нақты рұқсат views ішінде серверде тексеріледі."""
    r = get_role(request.user) if hasattr(request, "user") else None
    return {
        "user_role": r,
        "is_it": r in ("specialist", "manager"),
        "is_mgr": r == "manager",
    }
