from django.urls import path

from . import views

app_name = "tickets"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("tickets/", views.ticket_list, name="list"),
    path("tickets/export/", views.ticket_export, name="export"),
    path("tickets/new/", views.ticket_create, name="create"),
    path("tickets/<int:pk>/", views.ticket_detail, name="detail"),
    path("tickets/<int:pk>/edit/", views.ticket_edit, name="edit"),
    path("tickets/<int:pk>/manage/", views.ticket_manage, name="manage"),
    path("tickets/<int:pk>/take/", views.ticket_take, name="take"),
    path("tickets/<int:pk>/close/", views.ticket_close, name="close"),
    path("tickets/<int:pk>/cancel/", views.ticket_cancel, name="cancel"),
    path("tickets/<int:pk>/reopen/", views.ticket_reopen, name="reopen"),
    path("tickets/<int:pk>/rate/", views.ticket_rate, name="rate"),
    path("tickets/<int:pk>/archive/", views.ticket_archive, name="archive"),
    path("tickets/<int:pk>/comment/", views.comment_add, name="comment"),
]
