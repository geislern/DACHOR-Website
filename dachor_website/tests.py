""" Tests for the public website
"""
import datetime

from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from dachor_website.models import News


class WebsiteTests(TestCase):
    """ Test the website component
    """

    VIEWS = [
        'homepage', 'about', 'contact', 'events', 'impress', 'privacy'
    ]

    def test_views(self):
        """ Test whether opening a view returns an error
        """
        client = Client()

        for v in self.VIEWS:
            response = client.get(reverse('website:' + v))
            self.assertEqual(response.status_code, 200,
                             f"Loading view '{v}' produced error {response.status_code}")


class NewsTests(TestCase):  # pylint: disable=too-many-instance-attributes
    """
    Test posting news and announcing appearances.

    News with an event date are events: they appear in the news box like any
    other, are listed on the events page as well, and drop out after their day.
    """

    def setUp(self):
        self.date_today = today = timezone.localdate()
        day = datetime.timedelta(days=1)
        self.past = News.objects.create(
                title="Vergangenes Konzert", date=today - 30 * day, event_date=today - day)
        self.soon = News.objects.create(
                title="Sommerkonzert", date=today - 20 * day, event_date=today + 7 * day,
                event_time=datetime.time(19, 30), location="Orangerie Darmstadt")
        self.later = News.objects.create(
                title="Adventskonzert", date=today - 10 * day, event_date=today + 30 * day)
        self.hidden = News.objects.create(
                title="Noch geheim", date=today - day, event_date=today + 14 * day,
                published=False)
        self.scheduled = News.objects.create(title="Erst morgen", date=today + day)
        self.today = News.objects.create(title="Heute", date=today - 5 * day, event_date=today)
        self.today_timed = News.objects.create(
                title="Heute mit Uhrzeit", date=today - 6 * day, event_date=today,
                event_time=datetime.time(18, 0))
        self.announcement = News.objects.create(
                title="Neue Probenzeiten", date=today - 2 * day, text="Wir proben jetzt mittwochs.")
        self.expired = News.objects.create(
                title="Probe fiel gestern aus", date=today - 3 * day, show_until=today - day)
        self.last_day = News.objects.create(
                title="Probe fällt heute aus", date=today - 4 * day, show_until=today)

    def test_current_selects_the_right_news(self):
        """
        Test whether current() skips past events, expired, unpublished and scheduled news
        """
        current = list(News.objects.current())

        self.assertIn(self.announcement, current, "An announcement is not shown")
        self.assertIn(self.today, current, "An appearance today is not shown")
        self.assertIn(self.last_day, current, "News are hidden on their last day")
        self.assertNotIn(self.past, current, "A past appearance is shown")
        self.assertNotIn(self.expired, current, "News are shown after their last day")
        self.assertNotIn(self.hidden, current, "Unpublished news are shown")
        self.assertNotIn(self.scheduled, current, "News are shown before their publication date")

    def test_upcoming_events_are_events_only(self):
        """
        Test whether upcoming_events() contains only current events, earliest first,
        with events of unknown time after the others of their day
        """
        self.assertEqual(list(News.objects.upcoming_events()),
                         [self.today_timed, self.today, self.soon, self.later])

    def test_validation(self):
        """
        Test whether event details without an event date and an early show_until are rejected
        """
        cases = [
            (News(title="Meldung", location="St. Elisabeth"), 'location'),
            (News(title="Meldung", event_time=datetime.time(19, 30)), 'event_time'),
            (News(title="Meldung", date=self.date_today,
                  show_until=self.date_today - datetime.timedelta(days=1)), 'show_until'),
            (News(title="Meldung", url="javascript:alert(1)"), 'url'),
        ]
        for news, field in cases:
            with self.subTest(field=field), self.assertRaises(ValidationError) as raised:
                news.full_clean()
            self.assertIn(field, raised.exception.message_dict)

    def test_homepage_shows_the_latest_news(self):
        """
        Test whether the homepage shows the latest news of any kind, at most three
        """
        response = self.client.get(reverse('website:homepage'))

        self.assertContains(response, "Wir proben jetzt mittwochs.")
        self.assertContains(response, date_format(self.announcement.date, "j. F Y"))
        self.assertEqual(list(response.context['news']),
                         [self.announcement, self.last_day, self.today])

    def test_events_page_announces_upcoming_events_only(self):
        """
        Test whether the events page lists the upcoming appearances and keeps its descriptions
        """
        response = self.client.get(reverse('website:events'))

        for text in ["Sommerkonzert", "Orangerie Darmstadt", "19:30", "Adventskonzert",
                     "DA!CHOR Konzerte", "Kleinkunstabend", "Spendensingen", "Gottesdienste"]:
            self.assertContains(response, text)
        for text in ["Vergangenes Konzert", "Noch geheim", "Neue Probenzeiten"]:
            self.assertNotContains(response, text)

    def test_pages_work_without_any_news(self):
        """
        Test whether both pages still work when nothing is announced
        """
        News.objects.all().delete()

        self.assertNotContains(self.client.get(reverse('website:homepage')), "Neuigkeiten")
        self.assertContains(self.client.get(reverse('website:events')), "keine Termine")
