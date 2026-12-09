from datetime import timedelta
from urllib.parse import urlparse
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.contrib.staticfiles import finders
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Certificate, Registration, Seminar, StudentProfile


class CertiFlowTests(TestCase):
    def test_vercel_sqlite_schema_migrates_once_before_request(self):
        from certiflow import middleware

        middleware._schema_ready = False
        get_response = lambda request: request
        try:
            with patch.object(settings, "IS_VERCEL", True), patch.object(
                settings,
                "DATABASES",
                {
                    "default": {
                        "ENGINE": "django.db.backends.sqlite3",
                        "NAME": ":memory:",
                    }
                },
            ), patch("certiflow.middleware.call_command") as call_command:
                middleware_instance = middleware.VercelSQLiteSchemaMiddleware(
                    get_response
                )

                self.assertEqual(middleware_instance("response"), "response")
                self.assertEqual(middleware_instance("response"), "response")

                call_command.assert_called_once_with(
                    "migrate", interactive=False, verbosity=0
                )
        finally:
            middleware._schema_ready = False

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="student",
            email="reset-student@ua.edu.ph",
            password="test-password-123",
        )
        StudentProfile.objects.create(
            user=self.user,
            student_id="2013000122",
            role=StudentProfile.Role.STUDENT,
            role_approved=True,
        )
        self.seminar = Seminar.objects.create(
            title="Django Basics",
            description="A test seminar",
            starts_at=timezone.now() + timedelta(days=5),
            venue="Room 101",
            capacity=2,
            created_by=self.user,
        )

    def create_staff_user(self, role=StudentProfile.Role.OFFICER):
        user = get_user_model().objects.create_user(
            username=f"{role}-user",
            password="test-password-123",
        )
        StudentProfile.objects.create(
            user=user,
            student_id=f"20000000{get_user_model().objects.count():02d}",
            role=role,
            role_approved=True,
        )
        return user

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("dashboard"))
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('dashboard')}",
        )

    def test_vercel_production_hostname_is_allowed(self):
        response = self.client.get(
            reverse("dashboard"),
            HTTP_HOST="final-project-gilt-eta.vercel.app",
        )

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('dashboard')}",
        )

    def test_static_assets_are_collectable_for_vercel(self):
        self.assertEqual(settings.STATIC_URL, "/static/")
        self.assertIsNotNone(settings.STATIC_ROOT)
        self.assertTrue(finders.find("css/site.css"))
        self.assertTrue(finders.find("images/ua-seal.png"))

    def test_login_form_is_not_cached_and_accepts_its_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        response = client.get(reverse("login"))

        self.assertIn("no-store", response["Cache-Control"])
        csrf_token = response.cookies["csrftoken"].value
        response = client.post(
            reverse("login"),
            {
                "username": self.user.username,
                "password": "test-password-123",
                "csrfmiddlewaretoken": csrf_token,
            },
        )

        self.assertRedirects(response, reverse("dashboard"))

    def test_invalid_csrf_token_shows_recovery_instructions(self):
        client = Client(enforce_csrf_checks=True)
        client.cookies["csrftoken"] = "valid-cookie-token"

        response = client.post(
            reverse("login"),
            {"csrfmiddlewaretoken": "incorrect-form-token"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "reload the form", status_code=403)
        self.assertNotContains(
            response,
            "CSRF verification failed",
            status_code=403,
        )

    def test_seminar_api_returns_seat_availability(self):
        self.client.force_login(self.user)
        Registration.objects.create(user=self.user, seminar=self.seminar)

        response = self.client.get(
            reverse("seminar_availability_api", args=[self.seminar.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["registered_count"], 1)
        self.assertEqual(response.json()["seats_remaining"], 1)

    def test_student_can_self_register_for_seminar(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("registration_create"),
            {"seminar": self.seminar.pk},
        )

        self.assertRedirects(response, reverse("registration_list"))
        self.assertTrue(
            Registration.objects.filter(
                user=self.user,
                seminar=self.seminar,
            ).exists()
        )

    def test_seminar_card_register_button_posts_directly(self):
        self.client.force_login(self.user)

        list_response = self.client.get(reverse("seminar_list"))

        self.assertContains(
            list_response,
            f'<input type="hidden" name="seminar" value="{self.seminar.pk}">',
            html=True,
        )

        register_response = self.client.post(
            reverse("registration_create"),
            {"seminar": self.seminar.pk},
        )
        self.assertRedirects(register_response, reverse("registration_list"))

        list_response = self.client.get(reverse("seminar_list"))
        self.assertContains(list_response, "Registered")

    def test_registration_displays_registered_date_and_time(self):
        registration = Registration.objects.create(
            user=self.user,
            seminar=self.seminar,
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse("registration_list"))

        self.assertContains(response, "Registered at")
        self.assertContains(
            response,
            registration.registered_at.strftime("%m/%d/%Y"),
        )

    def test_manager_can_mark_attendance_and_issue_certificate(self):
        registration = Registration.objects.create(
            user=self.user,
            seminar=self.seminar,
        )
        manager = self.create_staff_user(StudentProfile.Role.OFFICER)
        self.client.force_login(manager)

        update_response = self.client.post(
            reverse("registration_update", args=[registration.pk]),
            {
                "user": self.user.pk,
                "seminar": self.seminar.pk,
                "status": Registration.Status.ATTENDED,
            },
        )

        self.assertRedirects(update_response, reverse("registration_list"))
        registration.refresh_from_db()
        self.assertEqual(registration.status, Registration.Status.ATTENDED)

        issue_response = self.client.post(
            reverse("certificate_issue", args=[registration.pk])
        )
        certificate = Certificate.objects.get(registration=registration)
        self.assertRedirects(
            issue_response,
            reverse("certificate_detail", args=[certificate.pk]),
        )

    def test_student_does_not_see_create_registration_link(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("seminar_list"))

        self.assertNotContains(response, "Create registration")
        self.assertContains(response, "Register for seminar")

    def test_student_can_browse_but_cannot_manage_seminars(self):
        self.client.force_login(self.user)

        list_response = self.client.get(reverse("seminar_list"))

        self.assertEqual(list_response.status_code, 200)
        self.assertContains(list_response, self.seminar.title)
        self.assertNotContains(list_response, "Create seminar")
        self.assertNotContains(list_response, "Edit</a>")
        self.assertNotContains(list_response, "Delete</a>")
        self.assertEqual(
            self.client.get(reverse("seminar_create")).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                reverse("seminar_update", args=[self.seminar.pk])
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                reverse("seminar_delete", args=[self.seminar.pk])
            ).status_code,
            403,
        )

    def test_approved_teacher_can_manage_seminars(self):
        teacher = self.create_staff_user(StudentProfile.Role.TEACHER)
        self.client.force_login(teacher)

        self.assertEqual(
            self.client.get(reverse("seminar_create")).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                reverse("seminar_update", args=[self.seminar.pk])
            ).status_code,
            200,
        )

    def test_dean_created_seminar_is_visible_to_all_roles_and_students_can_register(self):
        dean = self.create_staff_user(StudentProfile.Role.DEAN)
        starts_at = timezone.localtime(
            timezone.now() + timedelta(days=7)
        ).strftime("%Y-%m-%dT%H:%M")
        ends_at = timezone.localtime(
            timezone.now() + timedelta(days=7, hours=2)
        ).strftime("%Y-%m-%dT%H:%M")
        self.client.force_login(dean)

        response = self.client.post(
            reverse("seminar_create"),
            {
                "title": "Open to Everyone",
                "description": "A seminar for every UA role.",
                "starts_at": starts_at,
                "ends_at": ends_at,
                "venue": "Main Hall",
                "capacity": 30,
            },
        )

        self.assertRedirects(response, reverse("seminar_list"))
        seminar = Seminar.objects.get(title="Open to Everyone")
        attendees = [
            self.user,
            self.create_staff_user(StudentProfile.Role.OFFICER),
            self.create_staff_user(StudentProfile.Role.TEACHER),
            dean,
        ]
        for attendee in attendees:
            self.client.force_login(attendee)
            list_response = self.client.get(reverse("seminar_list"))
            self.assertContains(list_response, seminar.title)

        self.client.force_login(self.user)
        response = self.client.post(
            reverse("registration_create"),
            {"seminar": seminar.pk},
        )

        self.assertRedirects(response, reverse("registration_list"))
        self.assertTrue(
            Registration.objects.filter(user=self.user, seminar=seminar).exists()
        )

    def test_approved_officer_creates_registration_for_student(self):
        officer = self.create_staff_user()
        self.client.force_login(officer)

        response = self.client.post(
            reverse("registration_create"),
            {"user": self.user.pk, "seminar": self.seminar.pk},
        )

        self.assertRedirects(response, reverse("registration_list"))
        self.assertTrue(
            Registration.objects.filter(
                user=self.user,
                seminar=self.seminar,
            ).exists()
        )

    def test_registration_form_includes_seminar_availability_url(self):
        self.client.force_login(self.create_staff_user())

        response = self.client.get(reverse("registration_create"))

        availability_url = reverse(
            "seminar_availability_api",
            args=[self.seminar.pk],
        )
        self.assertContains(response, f'data-availability-url="{availability_url}"')

    def test_registration_form_displays_account_student_id(self):
        self.client.force_login(self.create_staff_user())

        response = self.client.get(reverse("registration_create"))

        self.assertContains(response, "Student ID: 2013000122")
        self.assertContains(response, 'name="user"')

    def test_manager_registration_form_includes_staff_without_student_ids(self):
        manager = self.create_staff_user(StudentProfile.Role.DEAN)
        participants = []
        for role in (
            StudentProfile.Role.OFFICER,
            StudentProfile.Role.TEACHER,
            StudentProfile.Role.DEAN,
        ):
            participant = get_user_model().objects.create_user(
                username=f"{role}-without-id",
                password="test-password-123",
            )
            StudentProfile.objects.create(
                user=participant,
                role=role,
                role_approved=True,
            )
            participants.append((participant, role))

        self.client.force_login(manager)
        response = self.client.get(reverse("registration_create"))

        for participant, role in participants:
            self.assertContains(
                response,
                f"{participant.username} — {role.label} — Student ID not set",
            )

        response = self.client.post(
            reverse("registration_create"),
            {
                "user": participants[0][0].pk,
                "seminar": self.seminar.pk,
            },
        )

        self.assertRedirects(response, reverse("registration_list"))
        self.assertTrue(
            Registration.objects.filter(
                user=participants[0][0],
                seminar=self.seminar,
            ).exists()
        )

    def test_registration_form_explains_when_no_upcoming_seminars_exist(self):
        self.client.force_login(self.create_staff_user())
        self.seminar.delete()

        response = self.client.get(reverse("registration_create"))

        self.assertContains(response, "No upcoming seminars available")
        self.assertContains(response, "Create a seminar")
        self.assertContains(response, 'type="submit" disabled')

    def test_signup_accepts_ua_email_and_logs_user_in(self):
        response = self.client.post(
            reverse("signup"),
            {
                "email": "student@ua.edu.ph",
                "student_id": "2013000123",
                "role": StudentProfile.Role.STUDENT,
                "password1": "CertiFlow-2026!",
                "password2": "CertiFlow-2026!",
            },
        )

        self.assertRedirects(response, reverse("dashboard"))
        user = get_user_model().objects.get(email="student@ua.edu.ph")
        self.assertEqual(user.username, "student@ua.edu.ph")
        self.assertTrue(user.is_active)
        self.assertIn("_auth_user_id", self.client.session)
        self.assertEqual(
            StudentProfile.objects.get(user=user).student_id,
            "2013000123",
        )
        self.assertEqual(
            StudentProfile.objects.get(user=user).role,
            StudentProfile.Role.STUDENT,
        )

    def test_signup_shows_password_strength_feedback(self):
        response = self.client.get(reverse("signup"))

        self.assertIn("no-store", response["Cache-Control"])
        self.assertContains(response, 'id="passwordStrengthMeter"')
        self.assertContains(response, "Password strength will update as you type.")

    def test_login_links_to_password_reset_form(self):
        response = self.client.get(reverse("login"))

        self.assertContains(response, "Forgot password?")
        self.assertContains(response, reverse("password_reset"))
        reset_response = self.client.get(reverse("password_reset"))
        self.assertContains(reset_response, "Send reset link")

    def test_signup_rejects_a_common_password(self):
        response = self.client.post(
            reverse("signup"),
            {
                "email": "weakpassword@ua.edu.ph",
                "student_id": "2013000124",
                "role": StudentProfile.Role.STUDENT,
                "password1": "password",
                "password2": "password",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This password is too common.")
        self.assertFalse(
            get_user_model().objects.filter(email="weakpassword@ua.edu.ph").exists()
        )

    def test_password_reset_flow_emails_a_link_and_changes_password(self):
        with self.settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"):
            response = self.client.post(
                reverse("password_reset"),
                {"email": self.user.email},
            )

            self.assertRedirects(response, reverse("password_reset_done"))
            self.assertEqual(len(mail.outbox), 1)

            reset_url = next(
                line
                for line in mail.outbox[0].body.splitlines()
                if "/accounts/reset/" in line
            )
            confirm_path = urlparse(reset_url).path
            uidb64, token = confirm_path.strip("/").split("/")[-2:]
            confirm_url = reverse(
                "password_reset_confirm",
                kwargs={"uidb64": uidb64, "token": token},
            )
            self.assertIn(confirm_url, mail.outbox[0].body)

            response = self.client.get(confirm_url)
            set_password_url = reverse(
                "password_reset_confirm",
                kwargs={"uidb64": uidb64, "token": "set-password"},
            )
            self.assertRedirects(response, set_password_url)

            new_password = "Reset-New-Password-2030!"
            response = self.client.post(
                set_password_url,
                {
                    "new_password1": new_password,
                    "new_password2": new_password,
                },
            )

        self.assertRedirects(response, reverse("password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new_password))

    def test_signup_rejects_non_numeric_student_id(self):
        response = self.client.post(
            reverse("signup"),
            {
                "email": "numericid@ua.edu.ph",
                "student_id": "2013A00122",
                "role": StudentProfile.Role.STUDENT,
                "password1": "CertiFlow-2026!",
                "password2": "CertiFlow-2026!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Student ID must contain digits only.")
        self.assertFalse(
            get_user_model().objects.filter(email="numericid@ua.edu.ph").exists()
        )

    def test_signup_rejects_non_ua_email(self):
        response = self.client.post(
            reverse("signup"),
            {
                "email": "student@gmail.com",
                "student_id": "2013000123",
                "role": StudentProfile.Role.STUDENT,
                "password1": "CertiFlow-2026!",
                "password2": "CertiFlow-2026!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Only UA email addresses ending in @ua.edu.ph are allowed.",
        )

    def test_requested_staff_role_needs_admin_approval(self):
        response = self.client.post(
            reverse("signup"),
            {
                "email": "teacher@ua.edu.ph",
                "student_id": "2013000123",
                "role": StudentProfile.Role.TEACHER,
                "password1": "CertiFlow-2026!",
                "password2": "CertiFlow-2026!",
            },
        )

        self.assertRedirects(response, reverse("dashboard"))
        user = get_user_model().objects.get(email="teacher@ua.edu.ph")
        profile = StudentProfile.objects.get(user=user)
        self.assertEqual(profile.role, StudentProfile.Role.TEACHER)
        self.assertFalse(profile.role_approved)
        response = self.client.get(reverse("registration_create"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Register for seminar")
        self.assertNotContains(response, "Create registration")
        self.assertEqual(
            self.client.get(reverse("seminar_create")).status_code,
            403,
        )

    def test_approved_teacher_can_see_all_student_registrations(self):
        Registration.objects.create(user=self.user, seminar=self.seminar)
        teacher = self.create_staff_user(StudentProfile.Role.TEACHER)
        self.client.force_login(teacher)

        response = self.client.get(reverse("registration_list"))

        self.assertContains(response, "Seminar registrations")
        self.assertContains(response, "student")
        self.assertContains(response, "2013000122")

    def test_officer_teacher_and_dean_can_self_register(self):
        for role in (
            StudentProfile.Role.OFFICER,
            StudentProfile.Role.TEACHER,
            StudentProfile.Role.DEAN,
        ):
            with self.subTest(role=role):
                participant = self.create_staff_user(role)
                seminar = Seminar.objects.create(
                    title=f"{role.title()} Seminar",
                    description="A seminar open to every approved role.",
                    starts_at=timezone.now() + timedelta(days=10),
                    venue="Hall",
                    capacity=20,
                    created_by=participant,
                )
                self.client.force_login(participant)

                response = self.client.post(
                    reverse("registration_create"),
                    {"seminar": seminar.pk},
                )

                self.assertRedirects(response, reverse("registration_list"))
                self.assertTrue(
                    Registration.objects.filter(
                        user=participant,
                        seminar=seminar,
                    ).exists()
                )

    def test_attended_participant_can_issue_and_view_certificate(self):
        registration = Registration.objects.create(
            user=self.user,
            seminar=self.seminar,
            status=Registration.Status.ATTENDED,
        )
        self.client.force_login(self.user)

        list_response = self.client.get(reverse("registration_list"))
        self.assertContains(list_response, "Get certificate")
        dashboard_response = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard_response, "Get certificate")

        response = self.client.post(
            reverse("certificate_issue", args=[registration.pk])
        )

        certificate = Certificate.objects.get(registration=registration)
        self.assertRedirects(
            response,
            reverse("certificate_detail", args=[certificate.pk]),
        )
        detail_response = self.client.get(
            reverse("certificate_detail", args=[certificate.pk])
        )
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, "Certificate of Completion")
        self.assertContains(detail_response, "Student")

    def test_manager_can_issue_certificate_for_attended_participant(self):
        registration = Registration.objects.create(
            user=self.user,
            seminar=self.seminar,
            status=Registration.Status.ATTENDED,
        )
        manager = self.create_staff_user(StudentProfile.Role.DEAN)
        self.client.force_login(manager)

        response = self.client.post(
            reverse("certificate_issue", args=[registration.pk])
        )

        certificate = Certificate.objects.get(registration=registration)
        self.assertRedirects(
            response,
            reverse("certificate_detail", args=[certificate.pk]),
        )
