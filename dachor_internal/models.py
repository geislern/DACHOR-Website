""" Models and signal handlers for user profiles
"""
import logging

from django.conf import settings
from django.contrib.admin.templatetags.admin_urls import admin_urlname
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage, mailers
from django.db import models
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
        return f"{self.user.first_name} {self.user.last_name} ({self.user.email})"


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

        mail = EmailMessage(
            f"[DA!CHOR Webseite] Neuer Benutzer '{instance.username}' angelegt",
                f"Ein neuer Nutzer {instance.first_name} {instance.last_name} "
                f"({instance.username}) hat sich registriert.\n\nFreigeben: {url}",
            settings.DEFAULT_FROM_EMAIL,
            settings.ADMIN_MAILS
        )
        # The mailers api has no fail_silently; catch instead, so that a mail
        # server problem cannot take down the signup that triggered the mail.
        try:
            mailers.default.send_messages([mail])
        except OSError:
            logger.warning("Could not notify admins about new user '%s'",
                           instance.username, exc_info=True)
