import uuid

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


class StudentProfile(models.Model):
    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        OFFICER = "officer", "Officer"
        TEACHER = "teacher", "Teacher"
        DEAN = "dean", "Dean"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="student_profile",
    )
    student_id = models.CharField(
        max_length=20,
        unique=True,
        blank=True,
        null=True,
        validators=[
            RegexValidator(
                regex=r"^[0-9]+$",
                message="Student ID must contain digits only.",
            )
        ],
    )
    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.STUDENT,
    )
    role_approved = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        if self.student_id == "":
            self.student_id = None
        if self.role == self.Role.STUDENT:
            self.role_approved = True
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user} — {self.student_id or 'Student ID not set'}"


class Seminar(models.Model):
    title = models.CharField(max_length=150)
    description = models.TextField()
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(default=timezone.now)
    venue = models.CharField(max_length=200)
    capacity = models.PositiveIntegerField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_seminars",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts_at", "title"]

    def __str__(self):
        return self.title

    @property
    def seats_remaining(self):
        registered = self.registrations.count()
        return max(self.capacity - registered, 0)

    @property
    def is_upcoming(self):
        return self.starts_at > timezone.now()

    @property
    def has_finished(self):
        return timezone.now() >= self.ends_at


class Registration(models.Model):
    class Status(models.TextChoices):
        REGISTERED = "registered", "Registered"
        ATTENDED = "attended", "Attended"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="seminar_registrations",
    )
    seminar = models.ForeignKey(
        Seminar,
        on_delete=models.CASCADE,
        related_name="registrations",
    )
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.REGISTERED,
    )
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-registered_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "seminar"],
                name="unique_user_seminar_registration",
            )
        ]

    def __str__(self):
        return f"{self.user} — {self.seminar}"


class Certificate(models.Model):
    registration = models.OneToOneField(
        Registration,
        on_delete=models.CASCADE,
        related_name="certificate",
    )
    certificate_code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-issued_at"]

    def __str__(self):
        return f"Certificate {self.certificate_code}"
