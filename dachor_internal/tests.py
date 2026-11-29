""" Tests for the internal area
"""
import datetime
import io
import re
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.management import call_command, CommandError
from django.db import transaction
from django.test import override_settings, SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from dachor.unittest_helpers import (attribute, find_tag, find_tag_with, form_fields,
                                     freeze_today, has_flag, MemberMixin)
from .forms import SignupForm
from .models import Profile, site_url, validate_birthday


@override_settings(SEND_MAILS=True)
class UserSignalTests(MemberMixin, TestCase):
    """ Test the post_save signal handlers for the user model
    """

    def create_user(self):
        """ Create a user the way a signup does, and commit, which sends the admin mail
        """
        with self.captureOnCommitCallbacks(execute=True):
            return self.create_member("jdoe", first_name="Jane", last_name="Doe")

    def test_no_mail_for_rolled_back_user(self):
        """ A user whose creation is rolled back is not announced to the admins
        """
        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(RuntimeError), transaction.atomic():
                self.create_member("jdoe", first_name="Jane", last_name="Doe")
                raise RuntimeError("signup failed")
        self.assertEqual(len(mail.outbox), 0)

    def test_profile_created_for_new_user(self):
        """ Creating a user creates exactly one profile for it
        """
        user = self.create_user()
        self.assertEqual(Profile.objects.filter(user=user).count(), 1)

    @override_settings(ALLOWED_HOSTS=['.dachor.example.org'])
    def test_admins_notified_about_new_user(self):
        """ Creating a user sends one mail to the admins linking to the user's admin page

        The host is spelled out rather than taken from site_url(), so the test
        also shows that the link is built from the configured host, here a pattern.
        """
        user = self.create_user()

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, settings.ADMIN_MAILS)
        self.assertIn(user.username, message.subject)
        self.assertIn("https://dachor.example.org"
                      f"{reverse('admin:auth_user_change', args=[user.pk])}",
                      message.body)

    @override_settings(SEND_MAILS=False)
    def test_no_mail_when_mails_disabled(self):
        """ No mail is sent when SEND_MAILS is off, but the profile is still created
        """
        user = self.create_user()
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(Profile.objects.filter(user=user).exists())

    @override_settings(ADMIN_MAILS=[])
    def test_no_warning_without_admins(self):
        """ Without admins configured, a signup sends nothing and logs no warning
        """
        with self.assertNoLogs("dachor_internal.models", level="WARNING"):
            self.create_user()
        self.assertEqual(len(mail.outbox), 0)

    def test_saving_existing_user_does_nothing(self):
        """ Saving an existing user neither creates another profile nor sends another mail
        """
        user = self.create_user()
        mail.outbox.clear()

        user.first_name = "Janet"
        user.save()

        self.assertEqual(Profile.objects.filter(user=user).count(), 1)
        self.assertEqual(len(mail.outbox), 0)

    def test_mail_failure_does_not_break_signup(self):
        """ A failing mail server is logged instead of preventing the user from being created
        """
        # Patch the mailers the handler calls rather than a particular backend, so the
        # test does not depend on which backend the test runner configures.
        # mailers.default builds a new backend on every access, so a patch of it would
        # not stick; hence mailers itself is replaced.
        with mock.patch("dachor_internal.models.mailers") as mailers, \
                self.assertLogs("dachor_internal.models", level="WARNING"):
            mailers.default.send_messages.side_effect = OSError("mail server down")
            user = self.create_user()

        mailers.default.send_messages.assert_called_once()

        self.assertTrue(get_user_model().objects.filter(pk=user.pk).exists())
        self.assertTrue(Profile.objects.filter(user=user).exists())


class SiteUrlTests(SimpleTestCase):
    """ Test the base URL used for links in mails
    """

    def test_uses_first_concrete_host(self):
        """ The first allowed host that names an actual host is used

        ALLOWED_HOSTS may hold patterns, which do not make a working link: a
        leading dot is dropped, a wildcard is skipped, and without any usable
        host the link points to the development server.
        """
        cases = [
            (["dachor.example.org", "www.dachor.example.org"], "https://dachor.example.org"),
            ([".dachor.example.org"], "https://dachor.example.org"),
            (["*", "dachor.example.org"], "https://dachor.example.org"),
            (["*"], "http://127.0.0.1:8000"),
            ([], "http://127.0.0.1:8000"),
        ]
        for hosts, expected in cases:
            with self.subTest(hosts=hosts), override_settings(ALLOWED_HOSTS=hosts):
                self.assertEqual(site_url(), expected)


class LogoutTests(MemberMixin, TestCase):
    """
    Test that logging out works.

    Django 5.0 dropped support for logging out via GET, so the logout control
    has to submit a POST. A regression here is quiet: an ordinary link still
    renders and still looks clickable, it just answers 405 when used.
    """

    @classmethod
    def setUpTestData(cls):
        cls.user = cls.create_member()

    def login(self, **kwargs):
        """
        Return a client logged in as the test user.
        """
        return self.member_client(self.user, **kwargs)

    def rendered_logout_form(self, client):
        """
        Return the logout form exactly as the navbar renders it.
        """
        html = client.get(reverse('website:homepage')).content.decode()
        form = find_tag(html, rf'<form[^>]*{re.escape(reverse("logout"))}[^>]*>.*?</form>')
        self.assertIsNotNone(form, "Navbar renders no logout form")
        return form

    def test_logout_is_a_post_form(self):
        """
        Test whether the navbar offers logout as a POST form including a CSRF token
        """
        form = self.rendered_logout_form(self.login())

        self.assertEqual((attribute(form, 'method') or '').lower(), 'post',
                         "Logout form is not submitted via POST")
        fields = form_fields(form)
        self.assertIn('csrfmiddlewaretoken', fields, "Logout form carries no CSRF token")
        self.assertEqual(fields.get('next'), reverse('website:homepage'),
                         "Logout form does not redirect to the homepage afterwards")

    def test_logout_via_rendered_form(self):
        """
        Test whether submitting the rendered form actually ends the session
        """
        # CSRF is enforced here so the test exercises the same path a browser does
        client = self.login(enforce_csrf_checks=True)
        form = self.rendered_logout_form(client)

        response = client.post(attribute(form, 'action'), form_fields(form))

        self.assertRedirects(response, reverse('website:homepage'))
        self.assertNotIn('_auth_user_id', client.session, "Session was not cleared on logout")

    def test_logout_rejects_get(self):
        """
        Test whether logging out via GET is refused, as it is since Django 5.0
        """
        response = self.login().get(reverse('logout'))

        self.assertEqual(response.status_code, 405,
                         "Logging out via GET should not be possible")

    def test_logout_requires_csrf_token(self):
        """
        Test whether logging out without a CSRF token is refused
        """
        response = self.login(enforce_csrf_checks=True).post(reverse('logout'), {'next': '/'})

        self.assertEqual(response.status_code, 403,
                         "Logging out without a CSRF token should not be possible")

    def test_logout_ignores_foreign_redirect(self):
        """
        Test whether a tampered redirect target cannot send users off-site

        Django ignores the unsafe target. As no LOGOUT_REDIRECT_URL is set, it then
        shows its logged out page instead of redirecting anywhere. Should a
        LOGOUT_REDIRECT_URL be set one day, this test has to expect that redirect.
        """
        client = self.login()

        response = client.post(reverse('logout'), {'next': 'https://evil.example/'})

        self.assertEqual(response.status_code, 200,
                         "Logout with a foreign target should show the logged out page")
        self.assertNotIn('_auth_user_id', client.session, "Session was not cleared on logout")


class ProfileTests(MemberMixin, TestCase):
    """ Test the profile model and its validation
    """

    def setUp(self):
        self.today = freeze_today(self)

    def test_birthday_must_be_in_the_past(self):
        """ Birthdays today or in the future are rejected, past ones accepted
        """
        past = self.today - datetime.timedelta(days=1)

        self.assertEqual(validate_birthday(past), past)
        for value in (self.today, self.today + datetime.timedelta(days=1)):
            with self.subTest(birthday=value):
                with self.assertRaises(ValidationError) as raised:
                    validate_birthday(value)
                # The message must also fit today, which is not in the future
                self.assertIn("Vergangenheit", raised.exception.messages[0])

    def test_birthday_uses_the_local_date(self):
        """ The site's time zone decides what today is, not UTC

        Shortly after midnight in Darmstadt it is still the day before in UTC,
        which is already a valid birthday then.
        """
        utc_date = timezone.now().date()
        self.assertLess(utc_date, self.today,
                        "The frozen moment does not lie between midnight in UTC and locally")
        self.assertEqual(validate_birthday(utc_date), utc_date)

    def test_str(self):
        """ A profile is shown with the name and email of its user
        """
        user = self.create_member("jdoe", first_name="Jane", last_name="Doe")
        self.assertEqual(str(user.profile), "Jane Doe (jdoe@example.org)")

    def test_str_without_name(self):
        """ A profile whose user has no name is shown with the username
        """
        user = self.create_member("jdoe")
        self.assertEqual(str(user.profile), "jdoe (jdoe@example.org)")


class SignupTests(MemberMixin, TestCase):
    """ Test signing up for the internal area
    """

    # Not named PASSWORD, which would also change the password of create_member
    # users; this one only has to pass the validators during signup
    SIGNUP_PASSWORD = 'a-Sufficiently-l0ng-password'

    def data(self, **overrides):
        """ Return valid signup form data, with ``overrides`` applied
        """
        data = {
            'user-username': 'jdoe',
            'user-email': 'jdoe@example.org',
            'user-first_name': 'Jane',
            'user-last_name': 'Doe',
            'user-password1': self.SIGNUP_PASSWORD,
            'user-password2': self.SIGNUP_PASSWORD,
            'profile-birthday': '1990-05-17',
            'profile-voice': Profile.Voices.ALT,
        }
        data.update(overrides)
        return data

    def test_signup_page_renders(self):
        """ The signup page offers a date picker for the birthday
        """
        response = self.client.get(reverse('internal:signup'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'type="date"')

    def test_signup_creates_inactive_user_with_profile(self):
        """ Signing up creates an inactive user whose profile holds the entered data
        """
        response = self.client.post(reverse('internal:signup'), self.data())

        self.assertRedirects(response, reverse('internal:not-confirmed'))
        user = get_user_model().objects.get(username='jdoe')
        self.assertFalse(user.is_active, "New users must wait for activation by an admin")
        self.assertEqual(user.email, 'jdoe@example.org')
        self.assertEqual(user.profile.voice, Profile.Voices.ALT)
        self.assertEqual(user.profile.birthday, datetime.date(1990, 5, 17))
        self.assertEqual(Profile.objects.count(), 1)

    @override_settings(SEND_MAILS=True)
    def test_signup_notifies_admins(self):
        """ Signing up through the page sends the admins a mail linking to the new user

        The signal tests cover the mail itself; this shows that signing up triggers it.
        """
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse('internal:signup'), self.data())

        user = get_user_model().objects.get(username='jdoe')
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, settings.ADMIN_MAILS)
        self.assertIn(reverse('admin:auth_user_change', args=[user.pk]), mail.outbox[0].body)

    def test_new_user_cannot_log_in_until_activated(self):
        """ A new account stays locked until an admin activates it
        """
        self.client.post(reverse('internal:signup'), self.data())

        self.assertFalse(self.client.login(username='jdoe', password=self.SIGNUP_PASSWORD),
                         "A new user could log in before being activated")

        user = get_user_model().objects.get(username='jdoe')
        user.is_active = True
        user.save()
        self.assertTrue(self.client.login(username='jdoe', password=self.SIGNUP_PASSWORD),
                        "An activated user cannot log in")

    def test_email_and_first_name_are_required(self):
        """ Unlike Django's default signup, email and first name must be given
        """
        for field in ('email', 'first_name'):
            with self.subTest(field=field):
                response = self.client.post(reverse('internal:signup'),
                                            self.data(**{f'user-{field}': ''}))

                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context['form']['user'].errors)
                self.assertFalse(get_user_model().objects.exists())

    def test_invalid_user_data_is_rejected(self):
        """ A taken username and mismatching passwords are reported and create no user
        """
        self.create_member('taken')
        cases = [
            ({'user-username': 'taken'}, 'username'),
            ({'user-password2': 'a-Different-l0ng-password'}, 'password2'),
        ]
        for overrides, field in cases:
            with self.subTest(field=field):
                response = self.client.post(reverse('internal:signup'), self.data(**overrides))

                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context['form']['user'].errors)
                self.assertFalse(get_user_model().objects.exclude(username='taken').exists())

    def test_future_birthday_is_rejected(self):
        """ The birthday is validated during signup too, and no user is created then
        """
        tomorrow = freeze_today(self) + datetime.timedelta(days=1)

        response = self.client.post(reverse('internal:signup'),
                                    self.data(**{'profile-birthday': tomorrow.isoformat()}))

        self.assertEqual(response.status_code, 200)
        self.assertIn('birthday', response.context['form']['profile'].errors)
        self.assertFalse(get_user_model().objects.exists())

    def test_save_without_commit_stores_nothing(self):
        """ Saving the form without commit leaves the database untouched
        """
        form = SignupForm(data=self.data())
        self.assertTrue(form.is_valid(), form.errors)

        objects = form.save(commit=False)

        self.assertEqual(objects['user'].username, 'jdoe')
        self.assertFalse(get_user_model().objects.exists())


class InternalPagesTests(MemberMixin, TestCase):
    """ Test the pages of the internal area
    """

    # Every page that only members may see. Changing the password is linked from the
    # navbar; it renders with the admin's templates, hence it is not in LayoutTests.
    MEMBER_PAGES = ['internal:start', 'internal:profile-edit', 'password_change']

    @classmethod
    def setUpTestData(cls):
        cls.user = cls.create_member(first_name="Jane")

    def setUp(self):
        self.client = self.member_client(self.user)

    def test_member_pages_require_login(self):
        """ Member pages are shown to members and redirect anonymous visitors to the login

        Without the redirect, a page reading the user's profile fails with a
        server error for anonymous visitors instead.
        """
        for name in self.MEMBER_PAGES:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)

        self.client.logout()
        for name in self.MEMBER_PAGES:
            url = reverse(name)
            for method in (self.client.get, self.client.post):
                with self.subTest(page=name, method=method.__name__):
                    self.assertRedirects(method(url), f"{reverse('login')}?next={url}")

    def test_start_page_greets_member(self):
        """ The start page greets the logged in member by first name
        """
        self.assertContains(self.client.get(reverse('internal:start')), "Hallo Jane")

    def test_not_confirmed_page(self):
        """ The page shown after signup is publicly reachable
        """
        self.client.logout()
        self.assertEqual(self.client.get(reverse('internal:not-confirmed')).status_code, 200)

    def test_profile_edit_shows_own_profile(self):
        """ The profile form is filled with the logged in user's data
        """
        self.user.profile.voice = Profile.Voices.TENOR
        self.user.profile.save()

        response = self.client.get(reverse('internal:profile-edit'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['form'].instance, self.user.profile)
        self.assertContains(response, 'type="date"')
        voice = find_tag_with(response.content.decode(), 'option', value=Profile.Voices.TENOR)
        self.assertIsNotNone(voice, "The voice choices are not rendered")
        self.assertTrue(has_flag(voice, 'selected'), "The stored voice is not preselected")

    def test_profile_edit_saves_changes(self):
        """ Submitting the profile form updates the profile and confirms it
        """
        response = self.client.post(reverse('internal:profile-edit'),
                                    {'birthday': '1985-01-02', 'voice': Profile.Voices.BASS},
                                    follow=True)

        self.assertRedirects(response, reverse('internal:profile-edit'))
        self.assertContains(response, "Informationen aktualisiert")
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.voice, Profile.Voices.BASS)
        self.assertEqual(self.user.profile.birthday, datetime.date(1985, 1, 2))

    def test_profile_edit_rejects_future_birthday(self):
        """ An invalid birthday is reported and not saved
        """
        tomorrow = freeze_today(self) + datetime.timedelta(days=1)

        response = self.client.post(reverse('internal:profile-edit'),
                                    {'birthday': tomorrow.isoformat(),
                                     'voice': Profile.Voices.BASS})

        self.assertEqual(response.status_code, 200)
        self.assertIn('birthday', response.context['form'].errors)
        self.user.profile.refresh_from_db()
        self.assertIsNone(self.user.profile.birthday)


class UserAdminTests(MemberMixin, TestCase):
    """ Test the user admin, which embeds the profile

    The admin configuration is declarative, so coverage counts it as tested on
    import; a wrong inline only fails on render.
    """

    def test_admin_pages_render(self):
        """ The list, add and change pages of users open, the latter with the profile
        """
        member = self.create_member("jdoe")
        member.profile.voice = Profile.Voices.TENOR
        member.profile.save()
        client = self.member_client(self.create_admin())

        responses = {}
        for name, args in [('changelist', []), ('add', []), ('change', [member.pk])]:
            with self.subTest(page=name):
                responses[name] = client.get(reverse(f'admin:auth_user_{name}', args=args))
                self.assertEqual(responses[name].status_code, 200)

        voice = find_tag_with(responses['change'].content.decode(), 'option',
                              value=Profile.Voices.TENOR)
        self.assertIsNotNone(voice, "The profile is not embedded in the user admin")
        self.assertTrue(has_flag(voice, 'selected'), "The stored voice is not preselected")

    def test_list_shows_active_state_and_birthday(self):
        """ Pending signups and birthdays can be seen in the list, without any mail
        """
        member = self.create_member("jdoe", is_active=False)
        member.profile.birthday = datetime.date(1990, 6, 16)
        member.profile.save()
        client = self.member_client(self.create_admin())

        response = client.get(reverse('admin:auth_user_changelist'), {'is_active__exact': '0'})
        self.assertContains(response, "jdoe")
        self.assertContains(response, "16. Juni 1990")

    def test_upcoming_birthday_filter(self):
        """ The filter finds tomorrow's and the next week's birthdays, 29 February included
        """
        freeze_today(self, datetime.date(2025, 2, 28))
        for username, birthday in [("tomorrow", datetime.date(2000, 2, 29)),
                                   ("nextweek", datetime.date(1990, 3, 5)),
                                   ("later", datetime.date(1990, 3, 20))]:
            member = self.create_member(username)
            member.profile.birthday = birthday
            member.profile.save()
        client = self.member_client(self.create_admin())

        for within, expected in [('1', {"tomorrow"}), ('7', {"tomorrow", "nextweek"})]:
            with self.subTest(within=within):
                response = client.get(reverse('admin:auth_user_changelist'),
                                      {'birthday_within': within})
                shown = {user.username for user in response.context['cl'].result_list}
                self.assertEqual(shown, expected)


@override_settings(SEND_MAILS=True)
class BirthdayNotificationTests(MemberMixin, TestCase):
    """ Test the notify_birthdays management command
    """

    def create_with_birthday(self, username, birthday, **extra):
        """ Create a member with the given birthday
        """
        user = self.create_member(username, first_name=username.title(), last_name="Doe",
                                  **extra)
        user.profile.birthday = birthday
        user.profile.save()
        return user

    def notify(self, today=datetime.date(2026, 6, 15)):
        """ Run the command on ``today``, starting with an empty outbox

        :return: the command's output
        """
        mail.outbox.clear()
        freeze_today(self, today)
        out = io.StringIO()
        call_command('notify_birthdays', stdout=out)
        return out.getvalue()

    def test_admins_notified_about_tomorrows_birthday(self):
        """ Only the birthday of tomorrow is mailed, with the age reached
        """
        self.create_with_birthday("anna", datetime.date(1990, 6, 16))
        self.create_with_birthday("bert", datetime.date(1990, 6, 15))
        self.create_with_birthday("carl", datetime.date(1990, 6, 17))
        out = self.notify()

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, settings.ADMIN_MAILS)
        self.assertEqual(message.subject, "[DA!CHOR Webseite] Geburtstage")
        self.assertEqual(message.body, "Am 16.06.2026 hat Geburtstag:\n\n- Anna Doe (wird 36)\n")
        self.assertIn("1 Geburtstag(e) verschickt", out)

    def test_several_birthdays_in_one_mail(self):
        """ All birthdays of tomorrow are listed in a single mail, sorted by name
        """
        self.create_with_birthday("bert", datetime.date(1985, 6, 16))
        self.create_with_birthday("anna", datetime.date(1990, 6, 16))
        self.notify()

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].body, "Am 16.06.2026 haben Geburtstag:\n\n"
                                              "- Anna Doe (wird 36)\n- Bert Doe (wird 41)\n")

    def test_inactive_users_are_skipped(self):
        """ Users not yet confirmed by an admin are not announced
        """
        self.create_with_birthday("anna", datetime.date(1990, 6, 16), is_active=False)
        self.notify()
        self.assertEqual(len(mail.outbox), 0)

    def test_no_mail_without_birthdays(self):
        """ No mail is sent if nobody has a birthday tomorrow, also not for missing birthdays
        """
        self.create_member("nobirthday")
        out = self.notify()
        self.assertEqual(len(mail.outbox), 0)
        self.assertIn("Morgen hat niemand Geburtstag.", out)

    @override_settings(SEND_MAILS=False)
    def test_no_mail_when_mails_disabled(self):
        """ No mail is sent when SEND_MAILS is off
        """
        self.create_with_birthday("anna", datetime.date(1990, 6, 16))
        out = self.notify()
        self.assertEqual(len(mail.outbox), 0)
        self.assertIn("SEND_MAILS ist deaktiviert", out)

    def test_leap_day_birthday(self):
        """ A birthday on 29 February is announced for 1 March in common years

        In leap years it is announced for 29 February itself, never for both days.
        """
        self.create_with_birthday("anna", datetime.date(2000, 2, 29))
        for today, expected in [(datetime.date(2025, 2, 28), "01.03.2025"),
                                (datetime.date(2024, 2, 28), "29.02.2024"),
                                (datetime.date(2024, 2, 29), None)]:
            with self.subTest(today=today):
                self.notify(today)
                if expected is None:
                    self.assertEqual(len(mail.outbox), 0)
                    continue
                self.assertEqual(len(mail.outbox), 1)
                self.assertIn(f"Am {expected} hat Geburtstag", mail.outbox[0].body)
                self.assertIn(f"Anna Doe (wird {today.year - 2000})", mail.outbox[0].body)

    def test_mail_failure_is_reported(self):
        """ A failing mail server makes the command fail, so that cron reports it
        """
        self.create_with_birthday("anna", datetime.date(1990, 6, 16))
        # See UserSignalTests.test_mail_failure_does_not_break_signup for why
        # mailers itself is replaced
        with mock.patch("dachor_internal.models.mailers") as mailers, \
                self.assertLogs("dachor_internal.models", level="WARNING"), \
                self.assertRaises(CommandError):
            mailers.default.send_messages.side_effect = OSError("mail server down")
            self.notify()
        mailers.default.send_messages.assert_called_once()

    @override_settings(ADMIN_MAILS=[])
    def test_no_admins_is_reported(self):
        """ Without admins to mail, the command fails, so that cron reports it
        """
        self.create_with_birthday("anna", datetime.date(1990, 6, 16))
        with self.assertRaisesMessage(CommandError, "ADMIN_MAILS"):
            self.notify()
        self.assertEqual(len(mail.outbox), 0)

    def test_programming_errors_are_raised(self):
        """ Errors other than mail server problems are raised, not logged
        """
        self.create_with_birthday("anna", datetime.date(1990, 6, 16))
        with mock.patch("dachor_internal.models.mailers") as mailers, \
                self.assertRaises(TypeError):
            mailers.default.send_messages.side_effect = TypeError("bad setting")
            self.notify()

    def test_username_used_without_name(self):
        """ A user without first and last name is announced by username, sorted by it
        """
        user = self.create_member("zoe")
        user.profile.birthday = datetime.date(1990, 6, 16)
        user.profile.save()
        self.create_with_birthday("anna", datetime.date(1990, 6, 16))
        self.notify()
        self.assertIn("- Anna Doe (wird 36)\n- zoe (wird 36)", mail.outbox[0].body)

    def test_line_breaks_in_names_are_removed(self):
        """ A line break in a name does not break the list in the mail
        """
        user = self.create_with_birthday("anna", datetime.date(1990, 6, 16))
        user.first_name = "Anna\nMaria"
        user.save()
        self.notify()
        self.assertIn("- Anna Maria Doe (wird 36)", mail.outbox[0].body)
