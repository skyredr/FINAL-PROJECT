from .models import StudentProfile


def can_manage_registrations(user):
    if not user.is_authenticated:
        return False
    if user.is_staff:
        return True

    return StudentProfile.objects.filter(
        user=user,
        role_approved=True,
        role__in=[
            StudentProfile.Role.OFFICER,
            StudentProfile.Role.TEACHER,
            StudentProfile.Role.DEAN,
        ],
    ).exists()


def can_manage_seminars(user):
    return can_manage_registrations(user)
