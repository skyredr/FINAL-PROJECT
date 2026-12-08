from django.contrib import admin

from .models import Certificate, Registration, Seminar, StudentProfile


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "student_id", "role", "role_approved")
    list_filter = ("role", "role_approved")
    search_fields = ("user__username", "student_id")


@admin.register(Seminar)
class SeminarAdmin(admin.ModelAdmin):
    list_display = ("title", "starts_at", "venue", "capacity", "created_by")
    list_filter = ("starts_at",)
    search_fields = ("title", "venue")


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ("user", "seminar", "status", "registered_at")
    list_filter = ("status", "seminar")
    search_fields = ("user__username", "seminar__title")


@admin.register(Certificate)
class CertificateAdmin(admin.ModelAdmin):
    list_display = ("certificate_code", "registration", "issued_at")
    search_fields = ("certificate_code", "registration__user__username")
