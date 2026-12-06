from django import template

register = template.Library()

STATUS_COLORS = {
    "new": "primary", "in_progress": "warning", "waiting": "info",
    "closed": "success", "cancelled": "secondary",
}
PRIORITY_COLORS = {"low": "secondary", "medium": "info", "high": "warning", "critical": "danger"}


@register.filter
def status_color(value):
    return STATUS_COLORS.get(value, "secondary")


@register.filter
def priority_color(value):
    return PRIORITY_COLORS.get(value, "secondary")


@register.filter
def fullname(user):
    if not user:
        return "-"
    return user.get_full_name() or user.username


@register.filter
def stars(value):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return ""
    return "★" * n + "☆" * (5 - n)
