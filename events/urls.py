from django.urls import path
from django.views.decorators.cache import never_cache

from . import views


urlpatterns = [
    path("accounts/signup/", never_cache(views.signup), name="signup"),
    path("", views.dashboard, name="dashboard"),
    path("seminars/", views.seminar_list, name="seminar_list"),
    path("seminars/new/", views.seminar_create, name="seminar_create"),
    path("seminars/<int:pk>/edit/", views.seminar_update, name="seminar_update"),
    path("seminars/<int:pk>/delete/", views.seminar_delete, name="seminar_delete"),
    path("registrations/", views.registration_list, name="registration_list"),
    path("registrations/new/", views.registration_create, name="registration_create"),
    path(
        "registrations/<int:pk>/edit/",
        views.registration_update,
        name="registration_update",
    ),
    path(
        "registrations/<int:pk>/delete/",
        views.registration_delete,
        name="registration_delete",
    ),
    path(
        "registrations/<int:pk>/certificate/",
        views.certificate_issue,
        name="certificate_issue",
    ),
    path("certificates/<int:pk>/", views.certificate_detail, name="certificate_detail"),
    path("api/seminars/", views.seminar_api, name="seminar_api"),
    path(
        "api/seminars/<int:pk>/availability/",
        views.seminar_availability_api,
        name="seminar_availability_api",
    ),
]
