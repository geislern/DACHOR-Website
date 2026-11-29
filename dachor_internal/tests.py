from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings, TestCase
from django.urls import reverse

from .models import Profile


@override_settings(SEND_MAILS=True)
class UserSignalTests(TestCase):
    """
    Test the post_save signal handlers for the user model
    """

    def create_user(self):
        """
        Create a user the way a signup does
        """
        return get_user_model().objects.create_user(
                "jdoe", "jdoe@example.org", "pw", first_name="Jane", last_name="Doe"
        )

    def test_profile_created_for_new_user(self):
        """
        Creating a user creates exactly one profile for it
        """
        user = self.create_user()
        self.assertEqual(Profile.objects.filter(user=user).count(), 1)

    def test_admins_notified_about_new_user(self):
        """
        Creating a user sends one mail to the admins linking to the user's admin page
        """
        user = self.create_user()

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, settings.ADMIN_MAILS)
        self.assertIn(user.username, message.subject)
        self.assertIn(reverse("admin:auth_user_change", args=[user.pk]), message.body)

    @override_settings(SEND_MAILS=False)
    def test_no_mail_when_mails_disabled(self):
        """
        No mail is sent when SEND_MAILS is off, but the profile is still created
        """
        user = self.create_user()
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(Profile.objects.filter(user=user).exists())

    def test_saving_existing_user_does_nothing(self):
        """
        Saving an existing user neither creates another profile nor sends another mail
        """
        user = self.create_user()
        mail.outbox.clear()

        user.first_name = "Janet"
        user.save()

        self.assertEqual(Profile.objects.filter(user=user).count(), 1)
        self.assertEqual(len(mail.outbox), 0)

    def test_mail_failure_does_not_break_signup(self):
        """
        A failing mail server is logged instead of preventing the user from being created
        """
        with mock.patch(
                "django.core.mail.backends.locmem.EmailBackend.send_messages",
                side_effect=OSError("mail server down"),
        ), self.assertLogs("dachor_internal.models", level="WARNING"):
            user = self.create_user()

        self.assertTrue(get_user_model().objects.filter(pk=user.pk).exists())
        self.assertTrue(Profile.objects.filter(user=user).exists())
