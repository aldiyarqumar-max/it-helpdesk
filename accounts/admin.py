from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User

from .models import Department, Profile


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "floor", "employee_count")
    search_fields = ("name",)

    @admin.display(description="Қызметкерлер саны")
    def employee_count(self, obj):
        return obj.employees.count()


class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    verbose_name_plural = "Профиль және рөл"


class UserAdmin(BaseUserAdmin):
    inlines = [ProfileInline]
    list_display = ("username", "first_name", "last_name", "get_role", "get_department", "is_active")
    list_filter = ("profile__role", "profile__department", "is_active")

    @admin.display(description="Рөлі")
    def get_role(self, obj):
        return obj.profile.get_role_display() if hasattr(obj, "profile") else "-"

    @admin.display(description="Бөлімі")
    def get_department(self, obj):
        return getattr(getattr(obj, "profile", None), "department", None) or "-"


admin.site.unregister(User)
admin.site.register(User, UserAdmin)
