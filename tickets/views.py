import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Profile
from accounts.utils import is_it_staff, is_manager, role_required

from . import services
from .forms import (CloseTicketForm, CommentForm, ManageTicketForm, RatingForm,
                    TicketFilterForm, TicketForm)
from .models import Category, Ticket

IT_ROLES = (Profile.Role.SPECIALIST, Profile.Role.MANAGER)


def error_text(exc):
    return " ".join(exc.messages)


def visible_tickets(user):
    """Сервер жағындағы қолжетімділік: қызметкер тек өз өтінімдерін көреді."""
    qs = Ticket.objects.select_related("category", "created_by", "assigned_to")
    if is_it_staff(user):
        return qs
    return qs.filter(created_by=user)


def get_ticket_for(user, pk):
    ticket = get_object_or_404(Ticket.objects.select_related("category", "created_by", "assigned_to"), pk=pk)
    if not services.can_view(ticket, user):
        raise PermissionDenied("Бұл өтінімді көруге рұқсат жоқ")
    return ticket


@login_required
def dashboard(request):
    user = request.user
    qs = visible_tickets(user).filter(is_archived=False)
    now = timezone.now()
    open_q = Q(status__in=Ticket.OPEN_STATUSES)
    stats = qs.aggregate(
        total=Count("id"),
        open=Count("id", filter=open_q),
        new=Count("id", filter=Q(status=Ticket.Status.NEW)),
        closed=Count("id", filter=Q(status=Ticket.Status.CLOSED)),
        overdue=Count("id", filter=open_q & Q(due_at__lt=now)),
        unassigned=Count("id", filter=open_q & Q(assigned_to__isnull=True)),
        mine=Count("id", filter=open_q & Q(assigned_to=user)),
        avg_rating=Avg("rating"),
    )
    context = {"stats": stats}

    if is_it_staff(user):
        context["my_queue"] = qs.filter(open_q, assigned_to=user).order_by("due_at")[:5]
        context["urgent"] = qs.filter(open_q, assigned_to__isnull=True).order_by("due_at")[:5]
        context["by_category"] = (
            Category.objects.annotate(n=Count("tickets", filter=Q(tickets__status__in=Ticket.OPEN_STATUSES)))
            .filter(n__gt=0).order_by("-n")
        )
    else:
        context["recent"] = qs.order_by("-created_at")[:5]

    if is_manager(user):
        context["workload"] = (
            User.objects.filter(profile__role__in=IT_ROLES)
            .annotate(
                open_n=Count("assigned_tickets", filter=Q(assigned_tickets__status__in=Ticket.OPEN_STATUSES)),
                closed_n=Count("assigned_tickets", filter=Q(assigned_tickets__status=Ticket.Status.CLOSED)),
                overdue_n=Count("assigned_tickets", filter=Q(
                    assigned_tickets__status__in=Ticket.OPEN_STATUSES, assigned_tickets__due_at__lt=now)),
                rating=Avg("assigned_tickets__rating"),
            )
            .order_by("-open_n")
        )
    return render(request, "tickets/dashboard.html", context)


def filtered_tickets(request):
    form = TicketFilterForm(request.GET or None)
    qs = visible_tickets(request.user)
    if form.is_valid():
        d = form.cleaned_data
        if not d.get("archived"):
            qs = qs.filter(is_archived=False)
        if q := d.get("q", "").strip():
            cond = Q(search_text__contains=q.lower())
            digits = q.upper().replace("IT-", "").lstrip("0")
            if digits.isdigit():
                cond |= Q(pk=int(digits))
            qs = qs.filter(cond)
        if d.get("status") == "open":
            qs = qs.filter(status__in=Ticket.OPEN_STATUSES)
        elif d.get("status"):
            qs = qs.filter(status=d["status"])
        if d.get("priority"):
            qs = qs.filter(priority=d["priority"])
        if d.get("category"):
            qs = qs.filter(category=d["category"])
        if d.get("assigned") == "me":
            qs = qs.filter(assigned_to=request.user)
        elif d.get("assigned") == "none":
            qs = qs.filter(assigned_to__isnull=True)
        if d.get("overdue"):
            qs = qs.filter(status__in=Ticket.OPEN_STATUSES, due_at__lt=timezone.now())
    else:
        qs = qs.filter(is_archived=False)
    return form, qs


@login_required
def ticket_list(request):
    form, qs = filtered_tickets(request)
    page = Paginator(qs, 10).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "tickets/ticket_list.html", {
        "form": form, "page": page, "querystring": params.urlencode(), "total": qs.count(),
    })


@role_required(Profile.Role.MANAGER)
def ticket_export(request):
    """Қосымша: сүзгіленген тізімді CSV (Excel) файлына шығару."""
    _, qs = filtered_tickets(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="tickets.csv"'
    response.write("﻿")  # Excel кириллицаны дұрыс ашуы үшін
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["Нөмір", "Тақырыбы", "Санат", "Басымдық", "Күйі", "Өтінім берген",
                     "Жауапты", "Құрылды", "Мерзімі", "Жабылды", "Баға"])
    fmt = lambda dt: timezone.localtime(dt).strftime("%d.%m.%Y %H:%M") if dt else ""
    for t in qs:
        writer.writerow([t.number, t.title, t.category, t.get_priority_display(), t.get_status_display(),
                         services.display(t.created_by), services.display(t.assigned_to),
                         fmt(t.created_at), fmt(t.due_at), fmt(t.closed_at), t.rating or ""])
    return response


@login_required
def ticket_create(request):
    form = TicketForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        ticket = services.create_ticket(form, request.user)
        if ticket.assigned_to:
            messages.success(
                request,
                f"Өтінім {ticket.number} тіркелді және маманға тағайындалды: "
                f"{services.display(ticket.assigned_to)}.",
            )
        else:
            messages.success(request, f"Өтінім {ticket.number} тіркелді. IT бөлімі жақын арада қарайды.")
        return redirect(ticket)
    return render(request, "tickets/ticket_form.html", {"form": form, "title": "Жаңа өтінім"})


@login_required
def ticket_edit(request, pk):
    ticket = get_ticket_for(request.user, pk)
    if not services.can_edit(ticket, request.user):
        raise PermissionDenied("Өтінімді тек авторы және тек «Жаңа» күйінде өңдей алады.")
    form = TicketForm(request.POST or None, instance=ticket)
    if request.method == "POST" and form.is_valid():
        form.save()
        services.log(ticket, request.user, "Өтінім мәтіні өңделді")
        messages.success(request, "Өзгерістер сақталды.")
        return redirect(ticket)
    return render(request, "tickets/ticket_form.html",
                  {"form": form, "title": f"{ticket.number} өңдеу", "ticket": ticket})


@login_required
def ticket_detail(request, pk):
    ticket = get_ticket_for(request.user, pk)
    it = is_it_staff(request.user)
    comments = ticket.comments.select_related("author")
    if not it:
        comments = comments.filter(is_internal=False)
    return render(request, "tickets/ticket_detail.html", {
        "ticket": ticket,
        "comments": comments,
        "history": ticket.history.select_related("user")[:30],
        "is_it": it,
        "can_edit": services.can_edit(ticket, request.user),
        "can_cancel": services.can_cancel(ticket, request.user),
        "is_owner": ticket.created_by_id == request.user.id,
        "manage_form": ManageTicketForm(instance=ticket) if it and ticket.is_open else None,
        "close_form": CloseTicketForm() if it and ticket.is_open else None,
        "comment_form": CommentForm(show_internal=it),
        "rating_form": RatingForm(),
    })


@require_POST
@role_required(*IT_ROLES)
def ticket_manage(request, pk):
    ticket = get_object_or_404(Ticket, pk=pk)
    if not ticket.is_open:
        messages.error(request, "Жабық өтінімнің параметрлерін өзгертуге болмайды.")
        return redirect(ticket)
    form = ManageTicketForm(request.POST, instance=ticket)
    if form.is_valid():
        services.apply_management_changes(ticket, form, request.user)
        messages.success(request, "Өтінім параметрлері жаңартылды.")
    else:
        for field_errors in form.errors.values():
            for e in field_errors:
                messages.error(request, e)
    return redirect("tickets:detail", pk=pk)


@require_POST
@role_required(*IT_ROLES)
def ticket_take(request, pk):
    ticket = get_object_or_404(Ticket, pk=pk)
    try:
        services.take_ticket(ticket, request.user)
        messages.success(request, f"{ticket.number} сізге тағайындалды.")
    except ValidationError as e:
        messages.error(request, error_text(e))
    return redirect(ticket)


@require_POST
@role_required(*IT_ROLES)
def ticket_close(request, pk):
    """Бизнес-ереже: жабу үшін жауапты маман шешім сипаттамасын енгізеді."""
    ticket = get_object_or_404(Ticket, pk=pk)
    form = CloseTicketForm(request.POST)
    form.is_valid()
    try:
        services.close_ticket(ticket, request.user, form.cleaned_data.get("resolution", ""))
        messages.success(request, f"{ticket.number} өтінімі жабылды.")
    except ValidationError as e:
        messages.error(request, "Өтінім жабылмады! " + error_text(e))
    return redirect(ticket)


@require_POST
@login_required
def ticket_cancel(request, pk):
    ticket = get_ticket_for(request.user, pk)
    try:
        services.cancel_ticket(ticket, request.user)
        messages.success(request, f"{ticket.number} өтінімінің күші жойылды.")
    except ValidationError as e:
        messages.error(request, error_text(e))
    return redirect(ticket)


@require_POST
@login_required
def ticket_reopen(request, pk):
    ticket = get_ticket_for(request.user, pk)
    try:
        services.reopen_ticket(ticket, request.user)
        messages.warning(request, "Өтінім қайта ашылды. Маман қайта қарайды.")
    except ValidationError as e:
        messages.error(request, error_text(e))
    return redirect(ticket)


@require_POST
@login_required
def ticket_rate(request, pk):
    ticket = get_ticket_for(request.user, pk)
    form = RatingForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Бағаны 1-ден 5-ке дейін таңдаңыз.")
        return redirect(ticket)
    try:
        services.rate_ticket(ticket, request.user, form.cleaned_data["rating"])
        messages.success(request, "Бағаңыз үшін рақмет!")
    except ValidationError as e:
        messages.error(request, error_text(e))
    return redirect(ticket)


@require_POST
@role_required(Profile.Role.MANAGER)
def ticket_archive(request, pk):
    ticket = get_object_or_404(Ticket, pk=pk)
    try:
        services.toggle_archive(ticket, request.user)
        messages.success(request, "Архив күйі өзгертілді.")
    except ValidationError as e:
        messages.error(request, error_text(e))
    return redirect(ticket)


@require_POST
@login_required
def comment_add(request, pk):
    ticket = get_ticket_for(request.user, pk)
    it = is_it_staff(request.user)
    form = CommentForm(request.POST, show_internal=it)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.ticket = ticket
        comment.author = request.user
        comment.save()
        # Қызметкер жауап берсе, «жауап күтуде» күйі автоматты «орындалуда» болады
        if not it and ticket.status == Ticket.Status.WAITING:
            ticket.status = Ticket.Status.IN_PROGRESS
            ticket.save(update_fields=["status", "updated_at"])
            services.log(ticket, request.user, "Қызметкер жауап берді: күй «Орындалуда»")
        messages.success(request, "Хабарлама қосылды.")
    else:
        messages.error(request, " ".join(form.errors.get("text", ["Қате."])))
    return redirect(f"{ticket.get_absolute_url()}#comments")


def permission_denied_view(request, exception=None):
    return render(request, "403.html", status=403)
