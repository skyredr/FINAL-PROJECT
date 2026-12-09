from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Exists, OuterRef, Subquery
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from .forms import RegistrationForm, SeminarForm, UAEmailUserCreationForm
from .models import Certificate, Registration, Seminar, StudentProfile
from .permissions import can_manage_registrations, can_manage_seminars
from .serializers import serialize_seminar


@never_cache
def csrf_failure(request, reason=""):
    return render(request, "registration/csrf_failure.html", status=403)


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    form = UAEmailUserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        role = form.cleaned_data["role"]
        StudentProfile.objects.create(
            user=user,
            student_id=form.cleaned_data["student_id"],
            role=role,
            role_approved=role == StudentProfile.Role.STUDENT,
        )
        login(request, user)
        if role == StudentProfile.Role.STUDENT:
            messages.success(request, "Your UA student account has been created.")
        else:
            messages.info(
                request,
                "Your account is ready. Your requested staff role needs administrator approval.",
            )
        return redirect("dashboard")
    return render(request, "registration/signup.html", {"form": form})


@never_cache
@login_required
def dashboard(request):
    manager = can_manage_registrations(request.user)
    registrations = Registration.objects.select_related(
        "seminar",
        "user",
        "certificate",
    )
    if not manager:
        registrations = registrations.filter(user=request.user)
    certificates = Certificate.objects.select_related(
        "registration",
        "registration__seminar",
        "registration__user",
    )
    if not manager:
        certificates = certificates.filter(registration__user=request.user)
    profile = StudentProfile.objects.filter(user=request.user).first()
    context = {
        "registration_count": registrations.count(),
        "certificate_count": certificates.count(),
        "upcoming_seminars": Seminar.objects.filter(
            starts_at__gt=timezone.now()
        ).order_by("starts_at")[:5],
        "my_registrations": registrations.order_by("-registered_at")[:5],
        "my_seminar_count": Seminar.objects.filter(created_by=request.user).count(),
        "my_certificates": certificates.order_by("-issued_at")[:5],
        "can_manage_registrations": manager,
        "can_manage_seminars": can_manage_seminars(request.user),
        "role_pending": bool(
            profile
            and profile.role != StudentProfile.Role.STUDENT
            and not profile.role_approved
        ),
    }
    return render(request, "events/dashboard.html", context)


@login_required
def seminar_list(request):
    seminars = (
        Seminar.objects.select_related("created_by")
        .annotate(registration_count=Count("registrations"))
        .annotate(
            is_registered_by_user=Exists(
                Registration.objects.filter(
                    seminar=OuterRef("pk"),
                    user=request.user,
                )
            )
        )
        .annotate(
            user_registered_at=Subquery(
                Registration.objects.filter(
                    seminar=OuterRef("pk"),
                    user=request.user,
                ).values("registered_at")[:1]
            )
        )
    )
    return render(
        request,
        "events/seminar_list.html",
        {
            "seminars": seminars,
            "can_manage_registrations": can_manage_registrations(request.user),
            "can_manage_seminars": can_manage_seminars(request.user),
        },
    )


@login_required
def seminar_create(request):
    if not can_manage_seminars(request.user):
        return HttpResponseForbidden(
            "Only approved officers, teachers, and deans can create seminars."
        )

    form = SeminarForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        seminar = form.save(commit=False)
        seminar.created_by = request.user
        seminar.save()
        messages.success(request, "Seminar created successfully.")
        return redirect("seminar_list")
    return render(
        request,
        "events/seminar_form.html",
        {"form": form, "page_title": "Create seminar"},
    )


@login_required
def seminar_update(request, pk):
    if not can_manage_seminars(request.user):
        return HttpResponseForbidden(
            "Only approved officers, teachers, and deans can edit seminars."
        )

    seminar = get_object_or_404(Seminar, pk=pk)
    form = SeminarForm(request.POST or None, instance=seminar)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Seminar updated successfully.")
        return redirect("seminar_list")
    return render(
        request,
        "events/seminar_form.html",
        {"form": form, "page_title": "Edit seminar"},
    )


@login_required
def seminar_delete(request, pk):
    if not can_manage_seminars(request.user):
        return HttpResponseForbidden(
            "Only approved officers, teachers, and deans can delete seminars."
        )

    seminar = get_object_or_404(Seminar, pk=pk)
    if request.method == "POST":
        seminar.delete()
        messages.success(request, "Seminar deleted.")
        return redirect("seminar_list")
    return render(
        request,
        "events/confirm_delete.html",
        {"object": seminar, "cancel_url": "seminar_list"},
    )


@login_required
def registration_list(request):
    manager = can_manage_registrations(request.user)
    registrations = Registration.objects.select_related(
        "seminar",
        "user",
        "user__student_profile",
        "certificate",
    )
    if not manager:
        registrations = registrations.filter(user=request.user)
    return render(
        request,
        "events/registration_list.html",
        {
            "registrations": registrations,
            "can_manage_registrations": manager,
        },
    )


@login_required
def registration_create(request):
    manager = can_manage_registrations(request.user)
    form = RegistrationForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        if manager:
            messages.success(request, "The student has been registered for the seminar.")
        else:
            messages.success(request, "You are registered for the seminar.")
        return redirect("registration_list")
    has_participants = (
        form.fields["user"].queryset.exists()
        if manager
        else True
    )
    has_available_seminars = form.fields["seminar"].queryset.exists()
    student_profile = StudentProfile.objects.filter(user=request.user).first()
    return render(
        request,
        "events/registration_form.html",
        {
            "form": form,
            "page_title": (
                "Create registration"
                if manager
                else "Register for a seminar"
            ),
            "has_participants": has_participants,
            "has_available_seminars": has_available_seminars,
            "can_manage_registrations": manager,
            "can_manage_seminars": can_manage_seminars(request.user),
            "student_id": (
                student_profile.student_id
                if student_profile and student_profile.student_id
                else ""
            ),
        },
    )


@login_required
def registration_update(request, pk):
    if not can_manage_registrations(request.user):
        return HttpResponseForbidden(
            "Only approved officers, teachers, and deans can edit registrations."
        )

    registration = get_object_or_404(Registration, pk=pk)
    form = RegistrationForm(
        request.POST or None,
        instance=registration,
        user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Registration updated.")
        return redirect("registration_list")
    has_participants = form.fields["user"].queryset.exists()
    has_available_seminars = form.fields["seminar"].queryset.exists()
    return render(
        request,
        "events/registration_form.html",
        {
            "form": form,
            "page_title": "Edit registration",
            "has_participants": has_participants,
            "has_available_seminars": has_available_seminars,
        },
    )


@login_required
def registration_delete(request, pk):
    registration = get_object_or_404(Registration, pk=pk)
    if (
        not can_manage_registrations(request.user)
        and registration.user_id != request.user.pk
    ):
        return HttpResponseForbidden("You can only cancel your own registration.")
    if request.method == "POST":
        registration.delete()
        messages.success(request, "Registration cancelled.")
        return redirect("registration_list")
    return render(
        request,
        "events/confirm_delete.html",
        {"object": registration, "cancel_url": "registration_list"},
    )


@login_required
def certificate_issue(request, pk):
    if request.method != "POST":
        return redirect("registration_list")
    registration = get_object_or_404(
        Registration.objects.select_related("seminar", "user", "user__student_profile"),
        pk=pk,
        status=Registration.Status.ATTENDED,
    )
    if (
        registration.user_id != request.user.pk
        and not can_manage_registrations(request.user)
    ):
        return HttpResponseForbidden(
            "You can only issue a certificate for your own attended registration."
        )
    certificate, _ = Certificate.objects.get_or_create(registration=registration)
    messages.success(request, "The digital certificate is ready.")
    return redirect("certificate_detail", pk=certificate.pk)


@login_required
def certificate_detail(request, pk):
    certificate = get_object_or_404(
        Certificate.objects.select_related(
            "registration__seminar",
            "registration__user",
            "registration__user__student_profile",
        ),
        pk=pk,
    )
    if (
        certificate.registration.user_id != request.user.pk
        and not can_manage_registrations(request.user)
    ):
        return HttpResponseForbidden("You cannot view this certificate.")
    return render(request, "events/certificate_detail.html", {"certificate": certificate})


@login_required
def seminar_api(request):
    seminars = Seminar.objects.annotate(registration_count=Count("registrations"))
    return JsonResponse({"seminars": [serialize_seminar(item) for item in seminars]})


@login_required
def seminar_availability_api(request, pk):
    seminar = get_object_or_404(
        Seminar.objects.annotate(registration_count=Count("registrations")),
        pk=pk,
    )
    return JsonResponse(serialize_seminar(seminar))
