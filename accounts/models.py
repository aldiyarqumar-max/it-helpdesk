from django.conf import settings
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver


class Department(models.Model):
    """Ұйымның бөлімі (анықтамалық). Мысалы: Бухгалтерия, Кадр бөлімі."""

    name = models.CharField("Атауы", max_length=120, unique=True)
    floor = models.CharField("Қабат / кабинет", max_length=50, blank=True)

    class Meta:
        verbose_name = "Бөлім"
        verbose_name_plural = "Бөлімдер"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Profile(models.Model):
    """Пайдаланушы профилі және рөлі (User-мен OneToOne байланыс)."""

    class Role(models.TextChoices):
        EMPLOYEE = "employee", "Қызметкер"
        SPECIALIST = "specialist", "IT маманы"
        MANAGER = "manager", "IT бөлім басшысы"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="profile", verbose_name="Пайдаланушы",
    )
    role = models.CharField("Рөлі", max_length=20, choices=Role.choices, default=Role.EMPLOYEE)
    department = models.ForeignKey(
        Department, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="employees", verbose_name="Бөлімі",
    )
    phone = models.CharField("Ішкі телефон", max_length=30, blank=True)

    class Meta:
        verbose_name = "Профиль"
        verbose_name_plural = "Профильдер"

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.get_role_display()})"

    @property
    def is_it_staff(self):
        """IT маманы немесе басшы - өтінімдерді өңдей алатындар."""
        return self.role in (self.Role.SPECIALIST, self.Role.MANAGER)

    @property
    def is_manager(self):
        return self.role == self.Role.MANAGER


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, **kwargs):
    """Жаңа пайдаланушы үшін профиль автоматты құрылады."""
    if created:
        role = Profile.Role.MANAGER if instance.is_superuser else Profile.Role.EMPLOYEE
        Profile.objects.get_or_create(user=instance, defaults={"role": role})
