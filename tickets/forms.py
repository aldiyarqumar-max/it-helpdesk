from django import forms
from django.contrib.auth.models import User

from .models import Category, Comment, Ticket


class BootstrapMixin:
    """Барлық өрістерге Bootstrap класын қосады."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.Select, forms.SelectMultiple)):
                widget.attrs.setdefault("class", "form-select")
            elif isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "form-check-input")
            else:
                widget.attrs.setdefault("class", "form-control")


def it_staff_queryset():
    return User.objects.filter(
        is_active=True, profile__role__in=["specialist", "manager"]
    ).order_by("first_name", "username")


class TicketForm(BootstrapMixin, forms.ModelForm):
    """Қызметкер өтінім құрады / өңдейді."""

    class Meta:
        model = Ticket
        fields = ("title", "category", "priority", "location", "description")
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Мысалы: Принтер басып шығармайды"}),
            "location": forms.TextInput(attrs={"placeholder": "Мысалы: 3-қабат, 305 кабинет"}),
            "description": forms.Textarea(
                attrs={"rows": 5, "placeholder": "Не болды? Қашаннан бері? Қандай қате шығады?"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(is_active=True)
        self.fields["category"].empty_label = "- санатты таңдаңыз -"

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if len(title) < 5:
            raise forms.ValidationError("Тақырып тым қысқа (кемінде 5 таңба).")
        return title

    def clean_description(self):
        text = self.cleaned_data["description"].strip()
        if len(text) < 15:
            raise forms.ValidationError("Мәселені толығырақ сипаттаңыз (кемінде 15 таңба).")
        return text


class ManageTicketForm(BootstrapMixin, forms.ModelForm):
    """IT маманы санатты, басымдықты, күйді және жауаптыны басқарады.
    «Жабылған» күйі бұл жерде жоқ - жабу тек шешім сипаттамасымен бөлек пішін арқылы."""

    class Meta:
        model = Ticket
        fields = ("category", "priority", "status", "assigned_to")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assigned_to"].queryset = it_staff_queryset()
        self.fields["assigned_to"].label_from_instance = lambda u: u.get_full_name() or u.username
        self.fields["status"].choices = [
            (v, l) for v, l in Ticket.Status.choices if v in Ticket.OPEN_STATUSES
        ]

    def clean(self):
        data = super().clean()
        status, assignee = data.get("status"), data.get("assigned_to")
        if status in (Ticket.Status.IN_PROGRESS, Ticket.Status.WAITING) and not assignee:
            self.add_error("assigned_to", "Бұл күй үшін жауапты маманды таңдаңыз.")
        return data


class CloseTicketForm(BootstrapMixin, forms.Form):
    # required=False әдейі қойылған: тексеруді services.close_ticket() серверде жасайды
    # және бизнес-ереже бойынша түсінікті хабарлама шығарады.
    resolution = forms.CharField(
        label="Шешім сипаттамасы", required=False,
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": "Не істелді? Мәселе қалай шешілді?"}),
    )


class CommentForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Comment
        fields = ("text", "is_internal")
        widgets = {"text": forms.Textarea(attrs={"rows": 3, "placeholder": "Хабарлама жазыңыз..."})}

    def __init__(self, *args, show_internal=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not show_internal:
            del self.fields["is_internal"]

    def clean_text(self):
        text = self.cleaned_data["text"].strip()
        if not text:
            raise forms.ValidationError("Бос хабарлама жіберуге болмайды.")
        return text


class RatingForm(forms.Form):
    rating = forms.TypedChoiceField(
        label="Бағаңыз", coerce=int,
        choices=[(i, "★" * i) for i in range(5, 0, -1)],
        widget=forms.Select(attrs={"class": "form-select"}),
    )


class TicketFilterForm(BootstrapMixin, forms.Form):
    q = forms.CharField(label="Іздеу", required=False,
                        widget=forms.TextInput(attrs={"placeholder": "Нөмір, тақырып, сипаттама..."}))
    status = forms.ChoiceField(label="Күйі", required=False,
                               choices=[("", "Барлық күй"), ("open", "Барлық ашық")] + list(Ticket.Status.choices))
    priority = forms.ChoiceField(label="Басымдық", required=False,
                                 choices=[("", "Барлық басымдық")] + list(Ticket.Priority.choices))
    category = forms.ModelChoiceField(label="Санат", required=False, queryset=Category.objects.all(),
                                      empty_label="Барлық санат")
    assigned = forms.ChoiceField(label="Жауапты", required=False, choices=[
        ("", "Барлығы"), ("me", "Маған тағайындалған"), ("none", "Тағайындалмаған"),
    ])
    overdue = forms.BooleanField(label="Тек мерзімі өткен", required=False)
    archived = forms.BooleanField(label="Архивті көрсету", required=False)
