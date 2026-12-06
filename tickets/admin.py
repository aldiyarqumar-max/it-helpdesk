from django.contrib import admin

from .models import Category, Comment, Ticket, TicketHistory


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "default_assignee", "is_active", "open_count")
    list_filter = ("is_active",)
    list_editable = ("is_active",)
    search_fields = ("name",)

    @admin.display(description="Ашық өтінімдер")
    def open_count(self, obj):
        return obj.tickets.filter(status__in=Ticket.OPEN_STATUSES).count()


class CommentInline(admin.TabularInline):
    model = Comment
    extra = 0
    readonly_fields = ("created_at",)


class HistoryInline(admin.TabularInline):
    model = TicketHistory
    extra = 0
    can_delete = False
    readonly_fields = ("user", "action", "created_at")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("number", "title", "category", "priority", "status", "created_by",
                    "assigned_to", "created_at", "due_at", "is_archived")
    list_filter = ("status", "priority", "category", "is_archived", "assigned_to")
    search_fields = ("search_text", "created_by__username")
    date_hierarchy = "created_at"
    readonly_fields = ("created_at", "updated_at", "closed_at")
    inlines = [CommentInline, HistoryInline]
    list_select_related = ("category", "created_by", "assigned_to")

    @admin.display(description="Нөмір", ordering="pk")
    def number(self, obj):
        return obj.number


@admin.register(TicketHistory)
class TicketHistoryAdmin(admin.ModelAdmin):
    list_display = ("ticket", "user", "action", "created_at")
    list_filter = ("user",)
    search_fields = ("action",)

    def has_change_permission(self, request, obj=None):
        return False  # тарихты өзгертуге болмайды
