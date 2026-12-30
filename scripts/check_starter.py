"""D2b: does the Django starter work on every Django version in dev100? Uses images that are already here.

uv run python -m scripts.check_starter

One container per version, four at a time. Runs the starter plus general checks: models without app_label, relations,
many-to-many, inheritance, a form, a template and a query, once as a script and once under the BODY tracer.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import docker

from agent.config import DATA_DIR
from agent.dataset import get_issue
from agent.flip import body_line, build
from agent.localize.trace import trace_body
from agent.sandbox import Sandbox, image_name
from agent.starter import starter_for

BODY = '''\
from django import forms
from django.contrib.auth.models import User
from django.template import Context, Template


class Author(models.Model):
    name = models.CharField(max_length=20)


class Book(models.Model):
    title = models.CharField(max_length=20)
    author = models.ForeignKey(Author, on_delete=models.CASCADE, related_name="books")
    readers = models.ManyToManyField(User)


class Novel(Book):
    pages = models.IntegerField(default=1)

    class Meta:
        app_label = "demo"


class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        fields = ["title"]


create_tables()
a = Author.objects.create(name="Ann")
n = Novel.objects.create(title="T", author=a)
n.readers.add(User.objects.create(username="u"))
create_tables()
got = [Book._meta.app_label, list(Author.objects.filter(books__title="T").values_list("name", flat=True)),
       n.readers.count(), Novel.objects.get().book_ptr.title, BookForm({"title": ""}).is_valid(),
       Template("{{ x }}").render(Context({"x": 1}))]
'''
WANT = ["demo", ["Ann"], 1, "T", False, "1"]


def images_by_version() -> dict[str, str]:
    """One dev100 issue per Django version whose image is here. eval20 is not used."""
    have = {t for im in docker.from_env(timeout=60).images.list() for t in im.tags}
    out: dict[str, str] = {}
    for i in json.loads((DATA_DIR / "dev100.json").read_text(encoding="utf-8"))["ids"]:
        if i.startswith("django__") and image_name(i) in have:
            out.setdefault(get_issue(i).version, i)
    return out


def check(item: tuple[str, str]) -> tuple[str, bool]:
    version, iid = item
    starter = starter_for("django/django")
    with Sandbox(iid, "starter-check") as sb:
        python = sb.exec("python -c 'import sys; print(sys.version.split()[0])'").stdout.strip()
        res = sb.run_repro(build(starter, BODY, WANT))
        calls, error = trace_body(sb, starter, BODY, body_line(starter))
    ok = res.passed and not error and bool(calls) and not any("schema" in c.file_path for c in calls)
    return f"Django {version} ({iid}, Python {python}): {'ok' if ok else 'FAILS'}  {res.failure_summary[-600:]} {error}", ok


def main() -> int:
    items = images_by_version()
    versions = {get_issue(i).version for i in json.loads((DATA_DIR / "dev100.json").read_text())["ids"] if "django" in i}
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(check, sorted(items.items())))
    print("\n".join(line for line, _ in results))
    if versions - set(items):
        print("no image for", ", ".join(sorted(versions - set(items))))
    return 0 if all(ok for _, ok in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
