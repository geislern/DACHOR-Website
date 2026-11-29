""" Management command to remind the admins of tomorrow's birthdays

Meant to be run once a day, e.g. by cron; the README has the crontab line. The
command keeps no state: a day it does not run for is not announced, and running
it twice on one day sends the mail twice.
"""
import datetime

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from dachor_internal.models import celebrated_dates, display_name, notify_admins, Profile


class Command(BaseCommand):
    """ Mail the admins which active users have their birthday tomorrow
    """
    help = "Benachrichtigt die Admins über die Geburtstage von morgen."

    def handle(self, *args, **options):
        if not settings.SEND_MAILS:
            self.stdout.write("SEND_MAILS ist deaktiviert, es wird keine Mail verschickt.")
            return

        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        matches = Q()
        for month, day in celebrated_dates(tomorrow):
            matches |= Q(birthday__month=month, birthday__day=day)
        profiles = Profile.objects.filter(matches, user__is_active=True).select_related('user')
        # Sort by the name the mail shows, which falls back to the username
        birthdays = sorted(((display_name(profile.user), tomorrow.year - profile.birthday.year)
                            for profile in profiles),
                           key=lambda birthday: birthday[0].casefold())
        if not birthdays:
            self.stdout.write("Morgen hat niemand Geburtstag.")
            return

        verb = "hat" if len(birthdays) == 1 else "haben"
        lines = "\n".join(f"- {name} (wird {age})" for name, age in birthdays)
        body = f"Am {tomorrow:%d.%m.%Y} {verb} Geburtstag:\n\n{lines}\n"
        if not notify_admins("[DA!CHOR Webseite] Geburtstage", body):
            # Fail, so that cron reports it; notify_admins logged the reason
            raise CommandError("Die Benachrichtigung konnte nicht verschickt werden "
                               "(ADMIN_MAILS leer oder Mailserver nicht erreichbar).")
        self.stdout.write(f"Benachrichtigung über {len(birthdays)} Geburtstag(e) verschickt.")
