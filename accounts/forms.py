from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Department, Profile


class RegisterForm(UserCreationForm):
    """Тіркелу пішіні. Өздігінен тіркелген адам әрқашан «Қызметкер» рөлін алады.
    IT маманы мен басшы рөлін тек басшы немесе админ береді."""

    first_name = forms.CharField(label="Аты", max_length=150)
    last_name = forms.CharField(label="Тегі", max_length=150)
    email = forms.EmailField(label="Email")
    department = forms.ModelChoiceField(
        label="Бөлімі", queryset=Department.objects.all(), required=True,
        empty_label="- бөлімді таңдаңыз -",
    )

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Бұл email бұрын тіркелген.")
        return email

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            profile = user.profile
            profile.department = self.cleaned_data["department"]
            profile.role = Profile.Role.EMPLOYEE
            profile.save()
        return user


class RoleForm(forms.ModelForm):
    """Басшы пайдаланушы рөлін өзгертеді."""

    class Meta:
        model = Profile
        fields = ("role", "department")
