from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.validators import RegexValidator
from django.utils import timezone

from .models import Registration, Seminar, StudentProfile
from .permissions import can_manage_registrations

STUDENT_ID_VALIDATOR = RegexValidator(
    regex=r"^[0-9]+$",
    message="Student ID must contain digits only.",
)


class UAEmailUserCreationForm(UserCreationForm):
    email = forms.EmailField(
        label="UA email address",
        help_text="Use an email ending in @ua.edu.ph.",
        widget=forms.EmailInput(
            attrs={
                "class": "form-control",
                "placeholder": "name@ua.edu.ph",
                "autocomplete": "email",
            }
        ),
    )
    student_id = forms.CharField(
        label="Student ID",
        max_length=20,
        validators=[STUDENT_ID_VALIDATOR],
        help_text="Enter your numeric student ID, for example 2013000122.",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "inputmode": "numeric",
                "autocomplete": "off",
            }
        ),
    )
    role = forms.ChoiceField(
        choices=StudentProfile.Role.choices,
        initial=StudentProfile.Role.STUDENT,
        help_text="Officer, Teacher, and Dean roles require administrator approval.",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("email",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].widget.attrs.update(
            {
                "class": "form-control",
                "autocomplete": "new-password",
                "data-password-strength-input": "",
            }
        )
        self.fields["password2"].widget.attrs.update(
            {"class": "form-control", "autocomplete": "new-password"}
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if not email.endswith("@ua.edu.ph"):
            raise forms.ValidationError(
                "Only UA email addresses ending in @ua.edu.ph are allowed."
            )
        if get_user_model().objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("A user with this email address already exists.")
        return email

    def clean_student_id(self):
        student_id = self.cleaned_data["student_id"].strip()
        if StudentProfile.objects.filter(student_id=student_id).exists():
            raise forms.ValidationError("This Student ID is already registered.")
        return student_id

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.username = self.cleaned_data["email"]
        if commit:
            user.save()
        return user


class SeminarForm(forms.ModelForm):
    starts_at = forms.DateTimeField(
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"type": "datetime-local"},
        ),
    )
    ends_at = forms.DateTimeField(
        label="Finish time",
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"type": "datetime-local"},
        ),
    )

    class Meta:
        model = Seminar
        fields = ["title", "description", "starts_at", "ends_at", "venue", "capacity"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "capacity": forms.NumberInput(attrs={"min": 1}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_starts_at(self):
        starts_at = self.cleaned_data["starts_at"]
        if starts_at <= timezone.now():
            raise forms.ValidationError("Choose a date and time in the future.")
        return starts_at

    def clean(self):
        cleaned_data = super().clean()
        starts_at = cleaned_data.get("starts_at")
        ends_at = cleaned_data.get("ends_at")
        if starts_at and ends_at:
            if ends_at <= starts_at:
                raise forms.ValidationError(
                    "Finish time must be after the start time."
                )
        return cleaned_data


class RegistrationForm(forms.ModelForm):
    class Meta:
        model = Registration
        fields = ["user", "seminar", "status"]

    def __init__(self, *args, user, **kwargs):
        self.requesting_user = user
        self.can_register_for_others = can_manage_registrations(user)
        super().__init__(*args, **kwargs)

        if self.can_register_for_others:
            participants = get_user_model().objects.filter(
                is_active=True,
                student_profile__isnull=False,
            ).select_related("student_profile").order_by("username")
            self.fields["user"].queryset = participants
            self.fields["user"].label = "Participant"
            self.fields["user"].widget.attrs["class"] = "form-select"
            self.fields["user"].required = False
            self.fields["status"].widget.attrs["class"] = "form-select"
            self.fields["status"].label = "Attendance status"
            self.fields["status"].required = False
            self.fields["status"].initial = Registration.Status.REGISTERED

            def participant_label(participant):
                profile = participant.student_profile
                student_id = (
                    f"Student ID: {profile.student_id}"
                    if profile.student_id
                    else "Student ID not set"
                )
                return (
                    f"{participant.get_full_name() or participant.username} "
                    f"— {profile.get_role_display()} "
                    f"— {student_id}"
                )

            self.fields["user"].label_from_instance = participant_label
        else:
            self.fields.pop("user")
            self.fields.pop("status")

        seminars = Seminar.objects.filter(starts_at__gt=timezone.now())
        if self.instance.pk:
            seminars = seminars | Seminar.objects.filter(pk=self.instance.seminar_id)
        self.fields["seminar"].queryset = seminars.distinct()
        self.fields["seminar"].label = "Choose a seminar"
        self.fields["seminar"].widget.attrs["class"] = "form-select"

    def clean_seminar(self):
        seminar = self.cleaned_data["seminar"]
        student = self.cleaned_data.get("user") or self.requesting_user
        existing = Registration.objects.filter(user=student, seminar=seminar)
        if self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise forms.ValidationError("You are already registered for this seminar.")

        registered_count = seminar.registrations.count()
        if registered_count >= seminar.capacity and (
            not self.instance.pk or self.instance.seminar_id != seminar.pk
        ):
            raise forms.ValidationError("This seminar has no seats remaining.")
        return seminar

    def save(self, commit=True):
        registration = super().save(commit=False)
        selected_user = self.cleaned_data.get("user") if self.can_register_for_others else None
        registration.user = selected_user or self.requesting_user
        if not self.cleaned_data.get("status"):
            registration.status = Registration.Status.REGISTERED
        if commit:
            registration.save()
        return registration
