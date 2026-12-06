from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

admin.site.site_header = "IT-қолдау өтінімдері - басқару"
admin.site.site_title = "Helpdesk Admin"
admin.site.index_title = "Анықтамалықтар мен жүйелік деректер"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", auth_views.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("accounts/", include("accounts.urls")),
    path("", include("tickets.urls")),
]

handler403 = "tickets.views.permission_denied_view"
