""" Models and signal handlers for user profiles
"""
import calendar
import logging

from django.conf import settings
from django.contrib.admin.templatetags.admin_urls import admin_urlname
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage, mailers
from django.db import models, transaction
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.urls import reverse_lazy
from django.utils import timezone

logger = logging.getLogger(__name__)


def validate_birthday(value):
    """
    Ensure a birthday is not in the future

    :param value: the birthday to validate
    :type value: datetime.date
    :return: the unchanged birthday
    :rtype: datetime.date
    :raises ValidationError: if the birthday is today or in the future
    """
    # The site's time zone decides what today is, as it does for the news
    if value < timezone.localdate():
        return value
    raise ValidationError(
            "Geburtstag muss in der Vergangenheit liegen. Dann lieber leer lassen :-)"
    )


def site_url():
    """
    Return the base URL under which the site is reachable, for links in mails

    ``ALLOWED_HOSTS`` may contain patterns instead of hostnames: a leading dot
    matches the domain and its subdomains, and ``*`` matches any host. The first
    entry that names a concrete host is used, with a leading dot dropped, since
    such a pattern also matches the domain itself.

    :return: the base URL without a trailing slash
    :rtype: str
    """
    for host in settings.ALLOWED_HOSTS:
        host = host.lstrip('.')
        if host and '*' not in host:
            return f"https://{host}"
    return "http://127.0.0.1:8000"


def celebrated_dates(day):
    """
    Return the (month, day) pairs of the birthdays celebrated on ``day``

    Who was born on 29 February celebrates on 1 March in years without leap day.

    :param day: the date to check
    :type day: datetime.date
    :rtype: list[tuple[int, int]]
    """
    dates = [(day.month, day.day)]
    if (day.month, day.day) == (3, 1) and not calendar.isleap(day.year):
        dates.append((2, 29))
    return dates


def display_name(user):
    """
    Return the name to refer to a user by in mails, on a single line

    :param user: the user to name
    :type user: User
    :return: first and last name, or the username if both are empty
    :rtype: str
    """
    # Collapse all whitespace: names are free text, and a line break in a
    # subject would make the mail invalid
    return " ".join(f"{user.first_name} {user.last_name}".split()) or user.username


def notify_admins(subject, body):
    """
    Mail the instance admins (``ADMIN_MAILS``)

    A failing mail server is logged instead of raised, so that it cannot take
    down whatever triggered the mail; callers check the return value instead.
    Other errors, e.g. from a misconfiguration, are raised.

    :param subject: the subject, without line breaks
    :type subject: str
    :param body: the plain text body
    :type body: str
    :return: whether the mail was sent; False if sending failed or there are no admins
    :rtype: bool
    """
    if not settings.ADMIN_MAILS:
        # A supported configuration, so not worth a warning on every signup
        logger.info("No ADMIN_MAILS configured, not sending mail '%s'", subject)
        return False
    mail = EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, settings.ADMIN_MAILS)
    # The mailers api has no fail_silently; catch instead. OSError covers SMTP and
    # network errors; anything else is a bug or a misconfiguration and is raised.
    try:
        mailers.default.send_messages([mail])
    except OSError:
        logger.warning("Could not send mail '%s' to the admins", subject, exc_info=True)
        return False
    return True


class Profile(models.Model):
    """
    Profile
    This model represents the profile of the user and contains additional information
    compared to the standard django user profile.
    """

    class Meta:
        verbose_name = "Profil"
        verbose_name_plural = "Profile"

    class Voices(models.TextChoices):
        """ Model choices for singing voices
        """
        SOPRAN = ('S', "Sopran")
        ALT = ('A', "Alt")
        TENOR = ('T', "Tenor")
        BASS = ('B', "Bass")

    user = models.OneToOneField(
            settings.AUTH_USER_MODEL, on_delete=models.CASCADE, primary_key=True
    )
    birthday = models.DateField(
            verbose_name="Geburtstag", blank=True, null=True, validators=[validate_birthday]
    )
    voice = models.CharField(
            verbose_name="Stimme", max_length=1, blank=False, choices=Voices.choices
    )

    def __str__(self):
        """
        String representation
        Returns the string representation of this object.
        :return: the string representation of this object
        :rtype: str
        """
        return f"{display_name(self.user)} ({self.user.email})"


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_profile(instance, created, **kwargs):
    """
    Create user profile
    Creates a user profile.
    :param instance: The user instance to be created
    :type instance: User
    :param created: An indicator if the profile was correctly created
    :type created: bool
    :param kwargs: The keyword arguments (including the signal's sender)
    :type kwargs: Any
    """
    if created:
        Profile.objects.create(user=instance)


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def user_saved_handler(instance, created, **kwargs):
    """ React to user creation by sending a notification mail to the instance admins
    """
    if created and settings.SEND_MAILS:
        path = reverse_lazy(admin_urlname(instance._meta, 'change'),
                            kwargs={'object_id': instance.pk})
        url = f"{site_url()}{path}"

        name = display_name(instance)
        if name != instance.username:
            name = f"{name} ({instance.username})"
        subject = f"[DA!CHOR Webseite] Neuer Benutzer '{instance.username}' angelegt"
        body = f"Ein neuer Nutzer {name} hat sich registriert.\n\nFreigeben: {url}"
        # Only mail once the user is saved for good, so that a rolled back signup
        # sends no link to a missing user and no transaction waits for the mail
        # server. A mail server problem must not take down the signup either,
        # which notify_admins takes care of.
        transaction.on_commit(lambda: notify_admins(subject, body))
