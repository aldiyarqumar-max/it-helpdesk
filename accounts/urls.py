from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("users/", views.user_list, name="user_list"),
    path("users/<int:pk>/role/", views.user_role_edit, name="user_role_edit"),
]
