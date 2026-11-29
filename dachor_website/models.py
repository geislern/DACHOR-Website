""" Models for the public website

News and announced appearances; the member models live in dachor_internal.
"""
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class NewsQuerySet(models.QuerySet):
    """ Queries selecting the news that are shown on the website
    """

    def current(self):
        """
        Published news whose publication date has come, without expired ones.

        Events are shown until the end of their day, plain news until the end of
        their show_until day.
        """
        today = timezone.localdate()
        return self.filter(published=True, date__lte=today).exclude(
                Q(show_until__lt=today) | Q(event_date__lt=today))

    def upcoming_events(self):
        """ Current events, earliest first
        """
        return self.current().filter(event_date__isnull=False).order_by(
                'event_date', F('event_time').asc(nulls_last=True))


class News(models.Model):
    """Neuigkeit
    A piece of news on the website, such as an announcement or an upcoming appearance.

    A news item with an event date is an event: it is also listed on the events page
    and disappears once its day is over.
    """

    class Meta:
        verbose_name = "Neuigkeit"
        verbose_name_plural = "Neuigkeiten"
        ordering = ['-date', '-id']

    title = models.CharField(verbose_name="Titel", max_length=200)
    date = models.DateField(verbose_name="Veröffentlichungsdatum", default=timezone.localdate,
                            help_text="Die Neuigkeit erscheint ab diesem Tag auf der Website.")
    show_until = models.DateField(verbose_name="Anzeigen bis", blank=True, null=True,
                                  help_text="Optional: Nach diesem Tag verschwindet die "
                                            "Neuigkeit von der Website. Auftritte "
                                            "verschwinden von selbst.")
    text = models.TextField(verbose_name="Text", blank=True)
    url = models.URLField(verbose_name="Link", blank=True,
                          help_text="Optional, z.B. weitere Informationen, Veranstalter "
                                    "oder Tickets.")
    event_date = models.DateField(verbose_name="Datum des Auftritts", blank=True, null=True,
                                  help_text="Nur für Auftritte. Macht die Neuigkeit zu "
                                            "einem Auftritt.")
    event_time = models.TimeField(verbose_name="Uhrzeit des Auftritts", blank=True, null=True,
                                  help_text="Leer lassen, solange die Uhrzeit noch nicht "
                                            "feststeht.")
    location = models.CharField(verbose_name="Ort", max_length=200, blank=True)
    published = models.BooleanField(verbose_name="Veröffentlicht", default=True,
                                    help_text="Nur veröffentlichte Neuigkeiten erscheinen "
                                              "auf der Website.")

    objects = NewsQuerySet.as_manager()

    @property
    def is_event(self):
        """ Whether this is an appearance rather than plain news
        """
        return self.event_date is not None

    def clean(self):
        """ Reject combinations the website cannot show sensibly
        """
        errors = {}
        if not self.is_event:
            if self.event_time:
                errors['event_time'] = "Eine Uhrzeit braucht ein Datum des Auftritts."
            if self.location:
                errors['location'] = "Ein Ort braucht ein Datum des Auftritts."
        if self.show_until and self.is_event:
            # current() would hide the event after show_until even before its day
            errors['show_until'] = ("Auftritte verschwinden von selbst nach ihrem Tag; "
                                    "zum vorzeitigen Ausblenden die Veröffentlichung "
                                    "zurücknehmen.")
        elif self.show_until and self.date and self.show_until < self.date:
            errors['show_until'] = "Darf nicht vor dem Veröffentlichungsdatum liegen."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        """String representation
        Returns the string representation of this object.
        :return: the string representation of this object
        :rtype: str
        """
        if self.is_event:
            return f"{self.event_date:%d.%m.%Y} {self.title}"
        return self.title
