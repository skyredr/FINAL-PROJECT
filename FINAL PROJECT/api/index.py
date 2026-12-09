import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "certiflow.settings")

from django.conf import settings
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application
from threading import Lock

django_application = get_wsgi_application()
schema_lock = Lock()


def app(environ, start_response):
    if settings.IS_VERCEL and not settings.DATABASE_URL:
        # Each Vercel instance has its own temporary SQLite database.
        with schema_lock:
            call_command("migrate", interactive=False, verbosity=0)
    return django_application(environ, start_response)
