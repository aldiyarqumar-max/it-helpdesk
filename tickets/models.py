from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone


class Category(models.Model):
    """Өтінім санаты (анықтамалық): Принтер, Желі, 1С, Пошта, т.б."""

    name = models.CharField("Атауы", max_length=100, unique=True)
    description = models.TextField("Сипаттамасы", blank=True)
    default_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="default_categories", verbose_name="Әдепкі жауапты маман",
        limit_choices_to={"profile__role__in": ["specialist", "manager"]},
        help_text="Толтырылса, жаңа өтінім осы маманға автоматты түрде тағайындалады.",
    )
    is_active = models.BooleanField("Белсенді", default=True)

    class Meta:
        verbose_name = "Санат"
        verbose_name_plural = "Санаттар"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Ticket(models.Model):
    """Техникалық қолдау өтінімі - жүйенің негізгі нысаны."""

    class Status(models.TextChoices):
        NEW = "new", "Жаңа"
        IN_PROGRESS = "in_progress", "Орындалуда"
        WAITING = "waiting", "Қызметкер жауабын күтуде"
        CLOSED = "closed", "Жабылған"
        CANCELLED = "cancelled", "Күші жойылған"

    class Priority(models.TextChoices):
        LOW = "low", "Төмен"
        MEDIUM = "medium", "Орташа"
        HIGH = "high", "Жоғары"
        CRITICAL = "critical", "Шұғыл"

    # Басымдық бойынша орындау мерзімі (SLA), сағатпен
    SLA_HOURS = {
        Priority.LOW: 72,
        Priority.MEDIUM: 24,
        Priority.HIGH: 8,
        Priority.CRITICAL: 2,
    }
    OPEN_STATUSES = (Status.NEW, Status.IN_PROGRESS, Status.WAITING)

    title = models.CharField("Тақырыбы", max_length=200)
    description = models.TextField("Мәселенің сипаттамасы")
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="tickets", verbose_name="Санаты",
    )
    priority = models.CharField(
        "Басымдығы", max_length=10, choices=Priority.choices, default=Priority.MEDIUM,
    )
    status = models.CharField(
        "Күйі", max_length=20, choices=Status.choices, default=Status.NEW, db_index=True,
    )
    location = models.CharField("Кабинет / орналасуы", max_length=100, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="created_tickets", verbose_name="Өтінім берген",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="assigned_tickets", verbose_name="Жауапты маман",
    )

    resolution = models.TextField("Шешім сипаттамасы", blank=True)
    rating = models.PositiveSmallIntegerField(
        "Қызмет бағасы", null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    is_archived = models.BooleanField("Архивте", default=False)
    # Іздеу үшін кіші әріппен сақталған мәтін (SQLite кириллицада icontains дұрыс істемейді)
    search_text = models.TextField(editable=False, blank=True, default="")

    created_at = models.DateTimeField("Құрылған уақыты", auto_now_add=True)
    updated_at = models.DateTimeField("Өзгертілген уақыты", auto_now=True)
    due_at = models.DateTimeField("Орындау мерзімі (SLA)", null=True, blank=True)
    closed_at = models.DateTimeField("Жабылған уақыты", null=True, blank=True)

    class Meta:
        verbose_name = "Өтінім"
        verbose_name_plural = "Өтінімдер"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.number} {self.title}"

    @property
    def number(self):
        return f"IT-{self.pk:05d}" if self.pk else "IT-жаңа"

    def get_absolute_url(self):
        return reverse("tickets:detail", args=[self.pk])

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES

    @property
    def is_overdue(self):
        return bool(self.is_open and self.due_at and timezone.now() > self.due_at)

    def calc_due_at(self, start=None):
        start = start or self.created_at or timezone.now()
        return start + timedelta(hours=self.SLA_HOURS[self.priority])

    def clean(self):
        """Бизнес-ереже модель деңгейінде де қорғалған:
        өтінімді жабу үшін жауапты маман мен шешім сипаттамасы міндетті."""
        errors = {}
        if self.status == self.Status.CLOSED:
            if not self.assigned_to_id:
                errors["assigned_to"] = "Өтінімді жабу үшін жауапты маман тағайындалуы керек."
            if len((self.resolution or "").strip()) < 10:
                errors["resolution"] = (
                    "Өтінімді жабу үшін шешім сипаттамасын енгізіңіз (кемінде 10 таңба)."
                )
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.due_at:
            self.due_at = self.calc_due_at()
        self.search_text = " ".join([self.title, self.description, self.resolution or ""]).lower()
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"search_text"}
        super().save(*args, **kwargs)


class Comment(models.Model):
    """Өтінім бойынша хат алмасу."""

    ticket = models.ForeignKey(
        Ticket, on_delete=models.CASCADE, related_name="comments", verbose_name="Өтінім",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="Авторы",
    )
    text = models.TextField("Мәтін")
    is_internal = models.BooleanField(
        "Ішкі ескертпе", default=False,
        help_text="Ішкі ескертпені тек IT мамандары көреді.",
    )
    created_at = models.DateTimeField("Уақыты", auto_now_add=True)

    class Meta:
        verbose_name = "Түсініктеме"
        verbose_name_plural = "Түсініктемелер"
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.author} - {self.ticket.number}"


class TicketHistory(models.Model):
    """Өтінімдегі әр өзгерістің тарихы (кім, қашан, не өзгертті)."""

    ticket = models.ForeignKey(
        Ticket, on_delete=models.CASCADE, related_name="history", verbose_name="Өтінім",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, verbose_name="Пайдаланушы",
    )
    action = models.CharField("Әрекет", max_length=255)
    created_at = models.DateTimeField("Уақыты", auto_now_add=True)

    class Meta:
        verbose_name = "Өзгеріс тарихы"
        verbose_name_plural = "Өзгерістер тарихы"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.ticket.number}: {self.action}"
