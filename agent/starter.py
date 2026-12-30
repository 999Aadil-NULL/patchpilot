"""D2b: the fixed code that runs before BODY in a flipped reproduction. Django only; other repos need no setup.

General knowledge of Django, nothing from any issue. Must run on Python 3.6 and on Django 3.0 to 5.0
(`uv run python -m scripts.check_starter` tests it in real containers).
"""
from __future__ import annotations

DJANGO = '''\
import sys, types, warnings
warnings.simplefilter("ignore")
demo = types.ModuleType("demo")
demo.__path__, demo.__file__ = ["/tmp/demo"], "/tmp/demo/__init__.py"
sys.modules["demo"] = demo
from django.conf import settings
settings.configure(
    SECRET_KEY="demo",
    ALLOWED_HOSTS=["*"],
    INSTALLED_APPS=["django.contrib.contenttypes", "django.contrib.auth", "demo"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    DEFAULT_AUTO_FIELD="django.db.models.AutoField",
    TEMPLATES=[{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}],
)
import django
django.setup()


def _configure_again(self, default_settings=None, **options):
    """A second settings.configure() would raise. Take over what can still change."""
    for name, value in options.items():
        if name not in ("INSTALLED_APPS", "DATABASES", "DEFAULT_AUTO_FIELD"):
            setattr(settings, name, value)


type(settings).configure = _configure_again
from django.apps import apps
from django.db import connection, models
sys.modules["demo.models"] = sys.modules["__main__"]
_find_app = apps.get_containing_app_config
apps.get_containing_app_config = lambda name: (
    apps.get_app_config("demo") if name == "__main__" else _find_app(name))


def create_tables():
    """Create the tables of all models defined so far."""
    have = set(connection.introspection.table_names())
    with connection.schema_editor() as editor:
        for model in apps.get_models():
            meta = model._meta
            if meta.managed and not meta.proxy and meta.db_table not in have:
                editor.create_model(model)
'''


def starter_for(repo: str) -> str:
    return DJANGO.rstrip("\n") if repo == "django/django" else ""
