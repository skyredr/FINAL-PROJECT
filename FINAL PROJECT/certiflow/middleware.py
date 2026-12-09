from threading import Lock

from django.conf import settings
from django.core.management import call_command


_schema_lock = Lock()
_schema_ready = False


class VercelSQLiteSchemaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        global _schema_ready

        if (
            settings.IS_VERCEL
            and settings.DATABASES["default"]["ENGINE"]
            == "django.db.backends.sqlite3"
            and not _schema_ready
        ):
            with _schema_lock:
                if not _schema_ready:
                    call_command("migrate", interactive=False, verbosity=0)
                    _schema_ready = True

        return self.get_response(request)
