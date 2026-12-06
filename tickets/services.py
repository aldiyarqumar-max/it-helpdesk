"""Өтінімдермен жұмыс істейтін бизнес-логика.

Барлық маңызды тексерулер осы жерде, яғни СЕРВЕР жағында орындалады.
Қате әрекет кезінде ValidationError көтеріледі, ал view оны пайдаланушыға
түсінікті хабарлама ретінде көрсетеді.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.utils import is_it_staff, is_manager

from .models import Ticket, TicketHistory

MIN_RESOLUTION_LENGTH = 10


def log(ticket, user, action):
    TicketHistory.objects.create(ticket=ticket, user=user, action=action)


@transaction.atomic
def create_ticket(form, user):
    ticket = form.save(commit=False)
    ticket.created_by = user
    ticket.status = Ticket.Status.NEW
    # Қосымша идея: санаттың әдепкі маманына автоматты тағайындау
    if ticket.category.default_assignee_id:
        ticket.assigned_to = ticket.category.default_assignee
    ticket.save()
    log(ticket, user, "Өтінім құрылды")
    if ticket.assigned_to:
        log(ticket, None, f"Автоматты тағайындалды: {display(ticket.assigned_to)}")
    return ticket


@transaction.atomic
def apply_management_changes(ticket, form, user):
    """IT маманы санатты, басымдықты, күйді және жауаптыны өзгертеді."""
    old = Ticket.objects.get(pk=ticket.pk)
    ticket = form.save(commit=False)
    if ticket.priority != old.priority:
        # Басымдық өзгерсе, SLA мерзімі қайта есептеледі
        ticket.due_at = ticket.calc_due_at(start=old.created_at)
    ticket.save()

    labels = {"category": "Санат", "priority": "Басымдық", "status": "Күй", "assigned_to": "Жауапты"}
    for field, label in labels.items():
        before, after = getattr(old, field), getattr(ticket, field)
        if before != after:
            if field in ("priority", "status"):
                before = getattr(old, f"get_{field}_display")()
                after = getattr(ticket, f"get_{field}_display")()
            elif field == "assigned_to":
                before, after = display(before), display(after)
            log(ticket, user, f"{label}: {before or '-'} → {after or '-'}")
    return ticket


@transaction.atomic
def take_ticket(ticket, user):
    if not ticket.is_open:
        raise ValidationError("Жабық немесе күші жойылған өтінімді алуға болмайды.")
    ticket.assigned_to = user
    if ticket.status == Ticket.Status.NEW:
        ticket.status = Ticket.Status.IN_PROGRESS
    ticket.save()
    log(ticket, user, f"{display(user)} өтінімді өзіне алды")


@transaction.atomic
def close_ticket(ticket, user, resolution):
    """МІНДЕТТІ БИЗНЕС-ЕРЕЖЕ (№31):
    Өтінімді жабу үшін ЖАУАПТЫ маман шешім сипаттамасын енгізеді.
    """
    resolution = (resolution or "").strip()

    if not ticket.is_open:
        raise ValidationError("Бұл өтінім бұрын жабылған немесе күші жойылған.")
    if ticket.assigned_to_id is None:
        raise ValidationError(
            "Өтінімге жауапты маман тағайындалмаған. Алдымен өтінімді өзіңізге алыңыз."
        )
    if ticket.assigned_to_id != user.id:
        raise ValidationError(
            f"Өтінімді тек жауапты маман ({display(ticket.assigned_to)}) жаба алады."
        )
    if len(resolution) < MIN_RESOLUTION_LENGTH:
        raise ValidationError(
            "Өтінімді жабу үшін шешім сипаттамасын енгізіңіз "
            f"(кемінде {MIN_RESOLUTION_LENGTH} таңба): не істелгенін жазыңыз."
        )

    ticket.resolution = resolution
    ticket.status = Ticket.Status.CLOSED
    ticket.closed_at = timezone.now()
    ticket.full_clean()  # модельдегі clean() тағы бір рет тексереді
    ticket.save()
    log(ticket, user, "Өтінім жабылды")


@transaction.atomic
def cancel_ticket(ticket, user):
    """Өтінімнің күшін жою (жою орнына - тарих сақталады)."""
    if not can_cancel(ticket, user):
        raise ValidationError(
            "Күшін жоюға болмайды: тек өз «Жаңа» өтініміңізді жоя аласыз "
            "(басшы кез келген ашық өтінімді жоя алады)."
        )
    ticket.status = Ticket.Status.CANCELLED
    ticket.save()
    log(ticket, user, "Өтінімнің күші жойылды")


@transaction.atomic
def reopen_ticket(ticket, user):
    if ticket.status != Ticket.Status.CLOSED or ticket.created_by_id != user.id:
        raise ValidationError("Тек өзіңіздің жабылған өтініміңізді қайта аша аласыз.")
    ticket.status = Ticket.Status.IN_PROGRESS
    ticket.closed_at = None
    ticket.rating = None
    ticket.save()
    log(ticket, user, "Қызметкер өтінімді қайта ашты (мәселе шешілмеген)")


@transaction.atomic
def rate_ticket(ticket, user, rating):
    if ticket.status != Ticket.Status.CLOSED or ticket.created_by_id != user.id:
        raise ValidationError("Тек өзіңіздің жабылған өтініміңізді бағалай аласыз.")
    ticket.rating = rating
    ticket.save(update_fields=["rating", "updated_at"])
    log(ticket, user, f"Қызмет бағаланды: {rating}/5")


@transaction.atomic
def toggle_archive(ticket, user):
    if not is_manager(user):
        raise ValidationError("Архивтеуге тек басшының рұқсаты бар.")
    if ticket.is_open:
        raise ValidationError("Ашық өтінімді архивке жіберуге болмайды. Алдымен жабыңыз.")
    ticket.is_archived = not ticket.is_archived
    ticket.save(update_fields=["is_archived", "updated_at"])
    log(ticket, user, "Архивке жіберілді" if ticket.is_archived else "Архивтен қайтарылды")


# --- Рұқсаттарды тексеретін көмекші функциялар ---

def can_view(ticket, user):
    return is_it_staff(user) or ticket.created_by_id == user.id


def can_edit(ticket, user):
    """Қызметкер өз өтінімін тек «Жаңа» күйінде өңдей алады."""
    return ticket.created_by_id == user.id and ticket.status == Ticket.Status.NEW


def can_cancel(ticket, user):
    if is_manager(user):
        return ticket.is_open
    return ticket.created_by_id == user.id and ticket.status == Ticket.Status.NEW


def display(user):
    if user is None:
        return ""
    return user.get_full_name() or user.username
