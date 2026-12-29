# Reproduction script audit

Fill in each `mark:` line with one of:

- `right`: the script fails because of the bug in the issue, and a correct fix would make it pass
- `wrong`: it fails for another reason, or it expects something the issue does not ask for
- `no_failure`: it does not fail on the unpatched code

One entry per issue, from its newest saved run. "accepted" means our own check counted the script as
valid; it does not mean the script is right. Regenerate with `uv run python -m scripts.audit_repro`
(marks are kept while the script is unchanged).

## django__django-10914

run: django__django-10914-20261104-171822
script id: 102afbfbe2d5
our check: rejected after 3 tries (exit 0): script exited 0 on the buggy code — it does not reproduce the issue

Issue (first 300 characters):

~~~~text
Set default FILE_UPLOAD_PERMISSION to 0o644.
Description
	
Hello,
As far as I can see, the ​File Uploads documentation page does not mention any permission issues.
What I would like to see is a warning that in absence of explicitly configured FILE_UPLOAD_PERMISSIONS, the permissions for a file uploa
~~~~

Script:

~~~~python
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
import os

settings.configure(
    INSTALLED_APPS=['django.contrib.staticfiles'],
    MEDIA_ROOT='/tmp/media',
    MEDIA_URL='/media/',
    USE_TZ=False,
    FILE_UPLOAD_PERMISSIONS=0o644,
)

import django
django.setup()

# Create a test file
test_file = SimpleUploadedFile('test.txt', b'Hello, world!')

# Save the file using the default storage
default_storage.save('test.txt', test_file)

# Check the file permissions
file_path = default_storage.path('test.txt')
file_permissions = os.stat(file_path).st_mode & 0o777

# Assert the file permissions are 0o644
assert file_permissions == 0o644, f"File permissions are {oct(file_permissions)}, expected 0o644"

print('OK')
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
(no output saved)
~~~~

mark: no_failure

## django__django-11099

run: pool/pool-qwen-k8/django__django-11099
script id: a75d27cddb5b
our check: accepted (exit 1)

Issue (first 300 characters):

~~~~text
UsernameValidator allows trailing newline in usernames
Description
	
ASCIIUsernameValidator and UnicodeUsernameValidator use the regex 
r'^[\w.@+-]+$'
The intent is to only allow alphanumeric characters as well as ., @, +, and -. However, a little known quirk of Python regexes is that $ will also ma
~~~~

Script:

~~~~python
from django.conf import settings
from django import setup
from django.contrib.auth.validators import ASCIIUsernameValidator, UnicodeUsernameValidator

settings.configure(
    INSTALLED_APPS=['django.contrib.auth'],
    DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}},
    USE_TZ=True,
)
setup()

def test_username_validator():
    validator_ascii = ASCIIUsernameValidator()
    validator_unicode = UnicodeUsernameValidator()

    # Test with a username ending with a newline
    username_with_newline = "testuser\n"
    assert not validator_ascii(username_with_newline), "ASCIIUsernameValidator should reject usernames ending with a newline"
    assert not validator_unicode(username_with_newline), "UnicodeUsernameValidator should reject usernames ending with a newline"

    # Test with a valid username
    valid_username = "testuser"
    assert validator_ascii(valid_username) is None, "ASCIIUsernameValidator should accept valid usernames"
    assert validator_unicode(valid_username) is None, "UnicodeUsernameValidator should accept valid usernames"

    print("OK")

if __name__ == "__main__":
    test_username_validator()
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
  File "/opt/miniconda3/envs/testbed/lib/python3.6/importlib/__init__.py", line 126, in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
  File "<frozen importlib._bootstrap>", line 994, in _gcd_import
  File "<frozen importlib._bootstrap>", line 971, in _find_and_load
  File "<frozen importlib._bootstrap>", line 955, in _find_and_load_unlocked
  File "<frozen importlib._bootstrap>", line 665, in _load_unlocked
  File "<frozen importlib._bootstrap_external>", line 678, in exec_module
  File "<frozen importlib._bootstrap>", line 219, in _call_with_frames_removed
  File "/testbed/django/contrib/auth/models.py", line 3, in <module>
    from django.contrib.contenttypes.models import ContentType
  File "/testbed/django/contrib/contenttypes/models.py", line 133, in <module>
    class ContentType(models.Model):
  File "/testbed/django/db/models/base.py", line 110, in __new__
    "INSTALLED_APPS." % (module, name)
RuntimeError: Model class django.contrib.contenttypes.models.ContentType doesn't declare an explicit app_label and isn't in an application in INSTALLED_APPS.
~~~~

mark: wrong

## django__django-12184

run: pool/pool-qwen-k8/django__django-12184
script id: eaa8bcfc43ac
our check: accepted (exit 1)

Issue (first 300 characters):

~~~~text
Optional URL params crash some view functions.
Description
	
My use case, running fine with Django until 2.2:
URLConf:
urlpatterns += [
	...
	re_path(r'^module/(?P<format>(html|json|xml))?/?$', views.modules, name='modules'),
]
View:
def modules(request, format='html'):
	...
	return render(...)
With
~~~~

Script:

~~~~python
from django.conf import settings
settings.configure(
    INSTALLED_APPS=['django.contrib.contenttypes', 'django.contrib.auth'],
    DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}},
    USE_TZ=False,
)
import django
django.setup()

from django.urls import re_path
from django.http import HttpResponse
from django.views.generic import View

def modules(request, format='html'):
    return HttpResponse(f"Format: {format}")

urlpatterns = [
    re_path(r'^module/(?P<format>(html|json|xml))/?$', modules, name='modules'),
]

from django.core.handlers.wsgi import WSGIHandler
application = WSGIHandler()

# Trigger the bug
response = application(environ={'REQUEST_METHOD': 'GET', 'PATH_INFO': '/module/'})
assert response.status_code == 200, "Expected 200 OK, got %s" % response.status_code

# Fix the bug
urlpatterns = [
    re_path(r'^module/(?P<format>html|json|xml)?/?$', modules, name='modules'),
]

# Trigger the fix
response = application(environ={'REQUEST_METHOD': 'GET', 'PATH_INFO': '/module/'})
assert response.status_code == 200, "Expected 200 OK, got %s" % response.status_code

print("OK")
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
Traceback (most recent call last):
  File "repro_issue.py", line 25, in <module>
    response = application(environ={'REQUEST_METHOD': 'GET', 'PATH_INFO': '/module/'})
TypeError: __call__() missing 1 required positional argument: 'start_response'
~~~~

mark: wrong

## django__django-13551

run: pool/pool-qwen-k8/django__django-13551
script id: adb734ff7c3f
our check: rejected after 3 tries (exit 1): script failed with ImproperlyConfigured, which is a script bug, not the reported issue

Issue (first 300 characters):

~~~~text
Changing user's email could invalidate password reset tokens
Description
	
Sequence:
Have account with email address foo@…
Password reset request for that email (unused)
foo@… account changes their email address
Password reset email is used
The password reset email's token should be rejected at that
~~~~

Script:

~~~~python
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

settings.configure(
    INSTALLED_APPS=['django.contrib.auth', 'django.contrib.contenttypes'],
    DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}},
    USE_TZ=False,
    SECRET_KEY='testsecret',
)

import django
django.setup()

User = get_user_model()

def test_token_invalidation_on_email_change():
    user = User.objects.create_user(username='testuser', email='foo@example.com', password='testpassword')
    token = default_token_generator.make_token(user)

    # Change the user's email
    user.email = 'bar@example.com'
    user.save()

    # Check if the token is still valid
    is_valid = default_token_generator.check_token(user, token)
    assert not is_valid, "Token should be invalidated after email change"

if __name__ == '__main__':
    test_token_invalidation_on_email_change()
    print('OK')
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
Traceback (most recent call last):
  File "repro_issue.py", line 3, in <module>
    from django.contrib.auth.tokens import default_token_generator
  File "/testbed/django/contrib/auth/tokens.py", line 107, in <module>
    default_token_generator = PasswordResetTokenGenerator()
  File "/testbed/django/contrib/auth/tokens.py", line 18, in __init__
    self.secret = self.secret or settings.SECRET_KEY
  File "/testbed/django/conf/__init__.py", line 83, in __getattr__
    self._setup(name)
  File "/testbed/django/conf/__init__.py", line 68, in _setup
    % (desc, ENVIRONMENT_VARIABLE))
django.core.exceptions.ImproperlyConfigured: Requested setting SECRET_KEY, but settings are not configured. You must either define the environment variable DJANGO_SETTINGS_MODULE or call settings.configure() before accessing settings.
~~~~

mark: wrong

## django__django-14016

run: pool/pool-qwen-k8/django__django-14016
script id: 158c2143b7b6
our check: accepted (exit 1)

Issue (first 300 characters):

~~~~text
"TypeError: cannot pickle" when applying | operator to a Q object
Description
	 
		(last modified by Daniel Izquierdo)
	 
Using a reference to a non-pickleable type of object such as dict_keys in a Q object makes the | operator fail:
>>> from django.db.models import Q
>>> Q(x__in={}.keys())
<Q: (AND
~~~~

Script:

~~~~python
from django.conf import settings
from django.db import models
from django.db.models import Q
import django

settings.configure(
    INSTALLED_APPS=['django.contrib.auth', 'django.contrib.contenttypes'],
    DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}},
    USE_TZ=False,
)
django.setup()

def test_q_or_operator():
    try:
        Q() | Q(x__in={}.keys())
    except TypeError as e:
        if 'cannot pickle' in str(e):
            raise AssertionError("Expected no exception, but got TypeError: %s" % e)
    else:
        print('OK')

test_q_or_operator()
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
    y = [deepcopy(a, memo) for a in x]
  File "/opt/miniconda3/envs/testbed/lib/python3.8/copy.py", line 210, in <listcomp>
    y = [deepcopy(a, memo) for a in x]
  File "/opt/miniconda3/envs/testbed/lib/python3.8/copy.py", line 161, in deepcopy
    rv = reductor(4)
TypeError: cannot pickle 'dict_keys' object

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "repro_issue.py", line 22, in <module>
    test_q_or_operator()
  File "repro_issue.py", line 18, in test_q_or_operator
    raise AssertionError("Expected no exception, but got TypeError: %s" % e)
AssertionError: Expected no exception, but got TypeError: cannot pickle 'dict_keys' object
~~~~

mark: right

## pallets__flask-4992

run: archive/qwen-v1/batch-pallets__flask-4992
script id: cc775ce6e0af
our check: accepted (exit 1)

Issue (first 300 characters):

~~~~text
Add a file mode parameter to flask.Config.from_file()
Python 3.11 introduced native TOML support with the `tomllib` package. This could work nicely with the `flask.Config.from_file()` method as an easy way to load TOML config files:

```python
app.config.from_file("config.toml", tomllib.load)
```

H
~~~~

Script:

~~~~python
from flask import Flask
import tomllib

app = Flask(__name__)

# This should fail with the original bug
try:
    app.config.from_file("config.toml", tomllib.load)
except TypeError as e:
    assert str(e) == "File must be opened in binary mode, e.g. use `open('foo.toml', 'rb')`"

# This should succeed with the fix
with open("config.toml", "rb") as file:
    app.config.from_mapping(tomllib.load(file))

print("OK")
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
Traceback (most recent call last):
  File "/testbed/repro_issue.py", line 8, in <module>
    app.config.from_file("config.toml", tomllib.load)
  File "/testbed/src/flask/config.py", line 264, in from_file
    with open(filename) as f:
         ^^^^^^^^^^^^^^
FileNotFoundError: [Errno 2] Unable to load configuration file (No such file or directory): '/testbed/config.toml'
~~~~

mark: wrong

## psf__requests-2317

run: qwen-v2-full-psf__requests-2317
script id: fa3241daa754
our check: accepted (exit 1)

Issue (first 300 characters):

~~~~text
method = builtin_str(method) problem
In requests/sessions.py is a command:

method = builtin_str(method)
Converts method from
b’GET’
to
"b'GET’"

Which is the literal string, no longer a binary string.  When requests tries to use the method "b'GET’”, it gets a 404 Not Found response.

I am using pyt
~~~~

Script:

~~~~python
import requests

def test_request_method():
    url = 'http://httpbin.org/get'
    method = b'GET'
    response = requests.request(method, url)
    assert response.status_code == 404, "Expected status code 404, got {}".format(response.status_code)

if __name__ == "__main__":
    test_request_method()
~~~~

Output on the unpatched code (last 15 lines):

~~~~text

Traceback (most recent call last):
  File "/testbed/repro_issue.py", line 10, in <module>
    test_request_method()
  File "/testbed/repro_issue.py", line 6, in test_request_method
    response = requests.request(method, url)
  File "/testbed/requests/api.py", line 49, in request
    return session.request(method=method, url=url, **kwargs)
  File "/testbed/requests/sessions.py", line 457, in request
    resp = self.send(prep, **send_kwargs)
  File "/testbed/requests/sessions.py", line 569, in send
    r = adapter.send(request, **kwargs)
  File "/testbed/requests/adapters.py", line 407, in send
    raise ConnectionError(err, request=request)
requests.exceptions.ConnectionError: ('Connection aborted.', gaierror(-3, 'Temporary failure in name resolution'))
~~~~

mark: wrong

## pytest-dev__pytest-11148

run: archive/qwen-v1/batch-pytest-dev__pytest-11148
script id: 33ea2f796039
our check: rejected after 3 tries (exit 1): script failed with ModuleNotFoundError, which is a script bug, not the reported issue

Issue (first 300 characters):

~~~~text
Module imported twice under import-mode=importlib
In pmxbot/pmxbot@7f189ad, I'm attempting to switch pmxbot off of pkg_resources style namespace packaging to PEP 420 namespace packages. To do so, I've needed to switch to `importlib` for the `import-mode` and re-organize the tests to avoid import err
~~~~

Script:

~~~~python
import sys
import pmxbot
import pmxbot.logging

def test_logger_store():
    assert hasattr(pmxbot.logging.Logger, 'store'), "Logger.store attribute not found"
    pmxbot.logging.Logger.store.message("logged", "testrunner", "some text")

if __name__ == "__main__":
    test_logger_store()
    print("OK")
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
Traceback (most recent call last):
  File "/testbed/repro_issue.py", line 2, in <module>
    import pmxbot
ModuleNotFoundError: No module named 'pmxbot'
~~~~

mark: wrong

## pytest-dev__pytest-7220

run: archive/qwen-v1/batch-pytest-dev__pytest-7220
script id: fa47b803141f
our check: rejected after 3 tries (exit 0): script exited 0 on the buggy code — it does not reproduce the issue

Issue (first 300 characters):

~~~~text
Wrong path to test file when directory changed in fixture
Files are shown as relative to new directory when working directory is changed in a fixture. This makes it impossible to jump to the error as the editor is unaware of the directory change. The displayed directory should stay relative to the o
~~~~

Script:

~~~~python
import os
import pytest

@pytest.fixture
def private_dir():
    out_dir = 'ddd'
    try:
        os.rmdir(out_dir)
    except OSError:
        pass
    os.mkdir(out_dir)
    old_dir = os.getcwd()
    os.chdir(out_dir)
    yield out_dir
    os.chdir(old_dir)

def test_show_wrong_path(private_dir):
    assert False
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
(no output saved)
~~~~

mark: no_failure

## pytest-dev__pytest-7432

run: pool/pool-qwen-k8/pytest-dev__pytest-7432
script id: db6ca771adc1
our check: accepted (exit 1)

Issue (first 300 characters):

~~~~text
skipping: --runxfail breaks pytest.mark.skip location reporting
pytest versions: 5.4.x, current master

When `@pytest.mark.skip`/`skipif` marks are used to skip a test, for example

```py
import pytest
@pytest.mark.skip
def test_skip_location() -> None:
    assert 0
```

the expected skip location r
~~~~

Script:

~~~~python
import pytest

def test_skip_location():
    pytest.skip("unconditional skip")

if __name__ == "__main__":
    result = pytest.main(["-rs", "--runxfail", __file__])
    assert result == 1, "Expected 1 failure, got {}".format(result)
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
============================= test session starts ==============================
platform linux -- Python 3.9.20, pytest-5.4.1.dev593+ge6e300e72.d20260815, py-1.11.0, pluggy-0.13.1
rootdir: /testbed, configfile: pyproject.toml
collected 1 item

repro_issue.py s                                                         [100%]

=========================== short test summary info ============================
SKIPPED [1] repro_issue.py:4: unconditional skip
============================== 1 skipped in 0.01s ==============================
Traceback (most recent call last):
  File "/testbed/repro_issue.py", line 8, in <module>
    assert result == 1, "Expected 1 failure, got {}".format(result)
AssertionError: Expected 1 failure, got 0
~~~~

mark: wrong

## sympy__sympy-12171

run: pool/pool-qwen-k8/sympy__sympy-12171
script id: 9fb86a1d202c
our check: accepted (exit 1)

Issue (first 300 characters):

~~~~text
matematica code printer does not handle floats and derivatives correctly
In its current state the mathematica code printer does not handle Derivative(func(vars), deriver) 
e.g. Derivative(f(t), t) yields Derivative(f(t), t) instead of D[f[t],t]

Also floats with exponents are not handled correctly e
~~~~

Script:

~~~~python
from sympy import symbols, Derivative, Float, Function
from sympy.printing.mathematica import mathematica_code

t = symbols('t')
f = symbols('f', cls=Function)

# Expected to fail with the current implementation
assert mathematica_code(Derivative(f(t), t)) == 'Derivative(f(t), t)'
assert mathematica_code(Float(1.0e-4)) == '1.0e-4'

print('OK')
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
/testbed/sympy/core/basic.py:3: DeprecationWarning: Using or importing the ABCs from 'collections' instead of from 'collections.abc' is deprecated since Python 3.3, and in 3.10 it will stop working
  from collections import Mapping
/testbed/sympy/plotting/plot.py:28: DeprecationWarning: Using or importing the ABCs from 'collections' instead of from 'collections.abc' is deprecated since Python 3.3, and in 3.10 it will stop working
  from collections import Callable
Traceback (most recent call last):
  File "/testbed/repro_issue.py", line 9, in <module>
    assert mathematica_code(Float(1.0e-4)) == '1.0e-4'
AssertionError
~~~~

mark: wrong

## sympy__sympy-12236

run: pool/pool-qwen-k8/sympy__sympy-12236
script id: bd3c0653916f
our check: rejected after 3 tries (exit 0): script exited 0 on the buggy code — it does not reproduce the issue

Issue (first 300 characters):

~~~~text
Wrong result with apart
```
Python 3.6.0 |Continuum Analytics, Inc.| (default, Dec 23 2016, 12:22:00) 
Type "copyright", "credits" or "license" for more information.

IPython 5.1.0 -- An enhanced Interactive Python.
?         -> Introduction and overview of IPython's features.
%quickref -> Quick ref
~~~~

Script:

~~~~python
from sympy import symbols, apart

a, t = symbols('a t', real=True)
bug = a * (-t + (-t + 1) * (2 * t - 1)) / (2 * t - 1)

# Expected to fail with an incorrect result
result = bug.subs(a, 1).apart(t)
expected = -t + 1/2 - 1/(2*(2*t - 1))
assert result != expected, f"Expected {expected}, but got {result}"
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
(no output saved)
~~~~

mark: no_failure

## sympy__sympy-12481

run: pool/pool-qwen-k8/sympy__sympy-12481
script id: f75be4ebc57b
our check: accepted (exit 1)

Issue (first 300 characters):

~~~~text
`Permutation` constructor fails with non-disjoint cycles
Calling `Permutation([[0,1],[0,1]])` raises a `ValueError` instead of constructing the identity permutation.  If the cycles passed in are non-disjoint, they should be applied in left-to-right order and the resulting permutation should be retur
~~~~

Script:

~~~~python
from sympy.combinatorics.permutations import Permutation

def test_permutation_non_disjoint_cycles():
    try:
        perm = Permutation([[0, 1], [0, 1]])
        assert perm.array_form == [1, 0], "Non-disjoint cycles should result in the identity permutation"
    except ValueError as e:
        assert str(e) == "there were repeated elements; to resolve cycles use Cycle((0, 1), (0, 1)).", "Expected ValueError with specific message"
        print("FAIL: Expected ValueError but got:", e)
    else:
        print("FAIL: Expected ValueError but got no exception")

if __name__ == "__main__":
    test_permutation_non_disjoint_cycles()
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
Traceback (most recent call last):
  File "/testbed/repro_issue.py", line 5, in test_permutation_non_disjoint_cycles
    perm = Permutation([[0, 1], [0, 1]])
  File "/testbed/sympy/combinatorics/permutations.py", line 900, in __new__
    raise ValueError('there were repeated elements; to resolve '
ValueError: there were repeated elements; to resolve cycles use Cycle(0, 1)(0, 1).

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "/testbed/repro_issue.py", line 14, in <module>
    test_permutation_non_disjoint_cycles()
  File "/testbed/repro_issue.py", line 8, in test_permutation_non_disjoint_cycles
    assert str(e) == "there were repeated elements; to resolve cycles use Cycle((0, 1), (0, 1)).", "Expected ValueError with specific message"
AssertionError: Expected ValueError with specific message
~~~~

mark: wrong

## sympy__sympy-18698

run: pool/pool-qwen-k8/sympy__sympy-18698
script id: b055e2898a53
our check: rejected after 3 tries (exit 0): script exited 0 on the buggy code — it does not reproduce the issue

Issue (first 300 characters):

~~~~text
sqf and sqf_list output is not consistant
The example below is wrong in the sense that we should have (x*_2 - 5_x + 6, 3) and not 2 factors of multiplicity 3.

```
>  sqf_list(  (x**2 + 1)  * (x - 1)**2 * (x - 2)**3 * (x - 3)**3  )

>  (1, [(x**2 + 1, 1), (x - 1, 2), (x - 3, 3), (x - 2, 3)])
```

wh
~~~~

Script:

~~~~python
from sympy import symbols, sqf_list

x = symbols('x')

# Expected to fail on the current buggy code
result = sqf_list((x**2 + 1) * (x - 1)**2 * (x - 2)**3 * (x - 3)**3, x)
assert result == (1, [(x**2 + 1, 1), (x - 1, 2), (x - 3, 3), (x - 2, 3)]), "Test failed: sqf_list does not combine factors of the same multiplicity"

print("OK")
~~~~

Output on the unpatched code (last 15 lines):

~~~~text
(no output saved)
~~~~

mark: no_failure
