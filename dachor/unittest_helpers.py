""" Helpers shared by the test suites of several apps
"""
import datetime
import html as html_module
import re
import zoneinfo
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client

# A fixed day the tests treat as today, so that they cannot flake around midnight
TODAY = datetime.date(2026, 6, 15)


def frozen_now(today=TODAY):
    """
    Return the moment the tests treat as now: shortly after midnight of ``today``.

    It is chosen so that in UTC it is still the day before. Code that takes
    today's date in UTC rather than in the site's time zone thus gets the wrong
    day and fails the tests, instead of only failing at night in production.

    :param today: the local date of the moment
    :return: an aware datetime in UTC
    """
    local = datetime.datetime.combine(today, datetime.time(0, 30),
                                      tzinfo=zoneinfo.ZoneInfo(settings.TIME_ZONE))
    now = local.astimezone(datetime.timezone.utc)
    # Not assert statements, which python -O would skip
    if now.date() >= today:
        raise AssertionError(f"{settings.TIME_ZONE} is not ahead of UTC")
    # A session started before the freeze expires two weeks after the real moment
    # it started; a frozen moment beyond that would quietly log such clients out
    real_now = datetime.datetime.now(datetime.timezone.utc)
    if now > real_now:
        # Most likely after changing TODAY, but a machine whose clock is behind
        # fails here as well, which would otherwise look like an unrelated error
        raise AssertionError(f"The frozen day {today} must not lie in the future, "
                             "or clients logged in before freezing lose their session. "
                             f"This machine's clock says it is {real_now:%Y-%m-%d %H:%M} UTC; "
                             "if that is wrong, fix the clock rather than the tests")
    return now


def frozen_today(today=TODAY):
    """
    Return a patcher that freezes ``timezone.now()`` at :func:`frozen_now`.

    Use it as a context manager where no running test is at hand, such as in
    ``setUpTestData``; inside a test, :func:`freeze_today` is simpler.

    ``timezone.localdate()`` and ``timezone.localtime()`` are frozen as well,
    as they ask ``now()`` for the current moment, even where they are referenced
    rather than called, such as in the default of ``News.date``. Only code that
    imported ``now`` itself, or uses ``datetime`` directly, is not frozen.

    Session expiry is frozen too. A client that logs in while frozen gets a
    session that expires two weeks after ``today``, which already lies in the
    past once the freeze ends, so the client then browses anonymously without
    any error. Log in before freezing, or keep the client inside the freeze.
    Logging in before freezing only works as the frozen day lies in the past, so
    that the session, which expires two weeks after the real moment of login,
    is still valid on it; :func:`frozen_now` refuses a day in the future.

    :param today: the local date to treat as today
    :return: the patcher, not yet started
    """
    return mock.patch('django.utils.timezone.now', return_value=frozen_now(today))


def freeze_today(test_case, today=TODAY):
    """
    Freeze ``timezone.now()`` on ``today`` for the rest of a test.

    The same limits as for :func:`frozen_today` apply.

    :param test_case: the running test, which undoes the freeze when it ends
    :param today: the local date to treat as today
    :return: the frozen date
    """
    patcher = frozen_today(today)
    patcher.start()
    test_case.addCleanup(patcher.stop)
    return today


# A tag, including attribute values that contain ">"
TAG = re.compile(r'''<[a-zA-Z][^\s/>]*(?:"[^"]*"|'[^']*'|[^'">])*>''')
# One attribute of a tag: its name and, if given, its value with any quotes
_ATTRIBUTE = re.compile(r'''([^\s"'<>/=]+)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s"'=<>`]+))?''')


def find_tag(html, pattern):
    """
    Return the first tag in ``html`` matching ``pattern``, or None.
    """
    match = re.search(pattern, html, re.S)
    return match.group(0) if match else None


def tags(html, tag_name=None):
    """
    Return every tag in ``html``, or only the ``<tag_name>`` tags.

    Unlike a pattern such as ``<a[^>]*>``, a ``>`` inside a quoted attribute
    value does not end the tag early. Closing tags are not returned.
    """
    found = TAG.findall(html)
    if tag_name is None:
        return found
    return [tag for tag in found
            if re.match(rf'<{re.escape(tag_name)}(?![^\s/>])', tag, re.I)]


def _attributes(tag):
    """
    Return the attributes of the first tag in ``tag`` as (name, value) pairs.

    The names are lower case, as HTML attribute names are case-insensitive.
    The value is the text between the quotes for a quoted value, and None for
    an attribute given without a value or with an unquoted one.
    Only the opening tag is read, so a whole element can be passed as well;
    the attributes of the elements inside it are not returned.
    """
    match = TAG.match(tag.lstrip())
    if not match:
        return []
    # Drop the tag name and the closing bracket
    body = re.sub(r'^<[^\s/>]*', '', match.group(0))[:-1]
    pairs = []
    for name, value in _ATTRIBUTE.findall(body):
        quoted = value[:1] in ('"', "'")
        pairs.append((name.lower(), value[1:-1] if quoted else None))
    return pairs


def attribute(tag, name):
    """
    Read a single attribute out of a rendered tag.

    Attribute order is deliberately not assumed, so that the tests depend on
    what a tag contains rather than on how the template happens to write it.
    The tag is parsed into its attributes, so neither ``data-name`` nor text
    inside another attribute's value, such as ``content="name='x'"``, counts as
    ``name``. Single and double quotes are both accepted. Unquoted values, such
    as ``value=T``, are not recognised and read as a missing attribute; Django
    always quotes the attributes it renders. Of repeated attributes, the first
    counts, as in a browser. Only the opening tag of an element is read.
    """
    for attribute_name, value in _attributes(tag):
        if attribute_name == name.lower():
            return value
    return None


def has_flag(tag, name):
    """
    Return whether a rendered tag carries the boolean attribute ``name``.

    Like :func:`attribute`, the tag is parsed into its attributes, so
    ``selected`` matches neither ``data-unselected`` nor ``class="selected"``.
    The attribute counts whatever its value, as a browser treats
    ``selected="selected"`` like ``selected``.
    """
    return any(attribute_name == name.lower() for attribute_name, _ in _attributes(tag))


def find_tag_with(html, tag_name, **attributes):
    """
    Return the first ``<tag_name>`` tag in ``html`` with the given attribute values, or None.

    Unlike a pattern for :func:`find_tag`, this does not depend on the order or
    quoting of the attributes.
    """
    for tag in tags(html, tag_name):
        if all(attribute(tag, name) == value for name, value in attributes.items()):
            return tag
    return None


# Input types a browser never submits, or only when they are the button clicked
_UNSUBMITTED_INPUT_TYPES = ('submit', 'image', 'button', 'reset', 'file')


def form_fields(form):
    """
    Return the values of the ``<input>`` elements of a rendered form, keyed by name.

    Only inputs are read; ``<select>``, ``<textarea>`` and ``<button>`` are not.
    Inputs a browser would not submit are left out: those without a name,
    disabled ones, unchecked checkboxes and radio buttons, and buttons such as
    ``type="submit"``, which a browser only submits when it is the one clicked.
    File inputs are left out too, as the test client posts files differently.
    Inputs disabled by an enclosing ``<fieldset disabled>`` are not recognised.
    An input without a value is submitted the way a browser does: as ``"on"``
    for a checkbox or radio button and as an empty string otherwise. The test
    client cannot post ``None``. As values are read with :func:`attribute`, an
    unquoted value is submitted as an empty string.
    """
    fields = {}
    for tag in tags(form, 'input'):
        name = attribute(tag, 'name')
        if name is None or has_flag(tag, 'disabled'):
            continue
        input_type = (attribute(tag, 'type') or '').lower()
        if input_type in _UNSUBMITTED_INPUT_TYPES:
            continue
        checkable = input_type in ('checkbox', 'radio')
        if checkable and not has_flag(tag, 'checked'):
            continue
        value = attribute(tag, 'value')
        if value is None:
            value = 'on' if checkable else ''
        fields[name] = value
    return fields


def css_classes(html):
    """
    Return every CSS class used anywhere in a rendered page.

    Classes are read from the ``class`` attribute of every tag, so text inside
    another attribute's value, such as ``title="class='x'"``, does not count.
    """
    return {
        css_class
        for tag in tags(html)
        for css_class in (attribute(tag, 'class') or '').split()
    }


def news_entry(html, title):
    """
    Return the list entry of a rendered news list that holds ``title``, or None.

    The entry is the innermost ``<li>`` that encloses the title, up to its
    matching ``</li>``, so nested lists neither widen nor cut it short. ``\\b``
    keeps the ``<link>`` tags in the page head from counting as list items.
    The title must make up the whole text between two tags, so that it neither
    matches a longer title containing it nor a mention elsewhere in the entry.
    The title is escaped the way the template autoescapes it. An entry whose
    ``</li>`` is omitted, as HTML would allow, is not found.
    """
    item_tags = [(m.start(), m.end(), m.group(1) is None)
                 for m in re.finditer(r'<li\b[^>]*>|(</li\s*>)', html)]
    escaped = re.escape(html_module.escape(title))
    for title_match in re.finditer(rf'>\s*{escaped}\s*(?=<)', html):
        # Items still open at the title, innermost last
        open_items = []
        for start, _, is_open in item_tags:
            if start >= title_match.start():
                break
            if is_open:
                open_items.append(start)
            elif open_items:
                open_items.pop()
        if not open_items:
            continue
        depth = len(open_items)
        for start, end, is_open in item_tags:
            if start < title_match.end():
                continue
            depth += 1 if is_open else -1
            if depth < len(open_items):
                return html[open_items[-1]:end]
        return None
    return None


class MemberMixin:
    """
    Create members and clients logged in as them.

    Mixed into test cases, so that how a test user is set up is defined once
    rather than in every test class that needs one.
    """

    PASSWORD = 'test-password'

    @classmethod
    def create_member(cls, username='tester', **extra):
        """
        Create a user with the shared test password.

        :param username: the username, also used to derive the email address
        :param extra: further fields for the user, such as ``first_name``
        :return: the new user
        """
        extra.setdefault('email', f"{username}@example.org")
        return get_user_model().objects.create_user(username, password=cls.PASSWORD, **extra)

    @classmethod
    def create_admin(cls, username='admin', **extra):
        """
        Create a superuser who may open every admin page.

        :param username: the username, as for :meth:`create_member`
        :param extra: further fields for the user
        :return: the new user
        """
        return cls.create_member(username, is_staff=True, is_superuser=True, **extra)

    @classmethod
    def member_client(cls, user, **kwargs):
        """
        Return a client logged in as ``user``.

        Fails loudly if the login is refused, for example for an inactive user,
        rather than handing out a client that silently browses anonymously.

        :param user: a user created by :meth:`create_member`
        :param kwargs: arguments for the client, such as ``enforce_csrf_checks``
        :return: the logged in client
        """
        client = Client(**kwargs)
        if not client.login(username=user.username, password=cls.PASSWORD):
            raise AssertionError(f"Could not log in as '{user.username}'")
        return client
