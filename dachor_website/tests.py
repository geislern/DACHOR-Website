""" Tests for the public website
"""
import datetime
import html as html_module
import re

from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.formats import date_format

from dachor.unittest_helpers import (attribute, css_classes, find_tag, find_tag_with,
                                     freeze_today, frozen_today, MemberMixin, news_entry,
                                     tags, TODAY)
from dachor_website import urls as website_urls
from dachor_website.models import News
from dachor_website.sitemaps import StaticViewSitemap
from dachor_website.views import AboutView, ContactView, EventsView, HomepageView, PrivacyView

# Every page of the public website, taken from its urls rather than listed by
# hand, so that a new page is checked by the tests below without being added here
VIEWS = [pattern.name for pattern in website_urls.urlpatterns]

# Classes the templates must not use. Almost all of them are no longer defined by
# Bootstrap 5; none raise an error when used, they simply do nothing, which is
# why they survive unnoticed in templates long after an upgrade. Grouped by the
# reason they are banned.
DEPRECATED_BOOTSTRAP_CLASSES = {
    # renamed to logical properties in Bootstrap 5
    'float-left', 'float-right',
    'text-left', 'text-right', 'border-left', 'border-right',
    'rounded-left', 'rounded-right', 'dropdown-menu-left', 'dropdown-menu-right',
    # renamed in Bootstrap 5
    'badge-pill', 'badge-primary', 'badge-secondary', 'badge-success', 'badge-danger',
    'badge-warning', 'badge-info', 'badge-light', 'badge-dark',
    'custom-select', 'custom-control', 'custom-checkbox', 'custom-radio',
    'custom-switch', 'custom-range', 'custom-file', 'embed-responsive', 'close',
    'font-weight-bold', 'font-weight-bolder', 'font-weight-normal', 'font-weight-light',
    'font-weight-lighter', 'rounded-sm', 'rounded-lg', 'form-control-file',
    'form-control-range',
    # dropped in Bootstrap 5 without a replacement
    'text-justify', 'form-group', 'form-row', 'form-inline', 'no-gutters',
    'jumbotron', 'card-deck', 'card-columns', 'btn-block', 'sr-only', 'sr-only-focusable',
    'input-group-append', 'input-group-prepend', 'font-italic', 'text-monospace',
    'pre-scrollable', 'media', 'media-body', 'thead-light', 'thead-dark', 'text-hide',
    # still defined, but deprecated as of Bootstrap 5.3 in favour of text-body-secondary
    'text-muted',
    # never defined by any Bootstrap version, the theme, or custom.css
    'fixed-top-sm',
}

# Families of Bootstrap 4 classes, including their responsive variants such as
# float-md-right, which the set above cannot list one by one.
DEPRECATED_BOOTSTRAP_PATTERNS = [
    # left/right spacing utilities such as ml-2, pr-md-0 or mr-auto, renamed to
    # ms-, me-, ps- and pe- in Bootstrap 5
    re.compile(r'^[mp][lr]-(?:(?:sm|md|lg|xl|xxl)-)?(?:[0-5]|n[1-5]|auto)$'),
    # responsive left/right utilities, renamed to start/end in Bootstrap 5
    re.compile(r'^(?:float|text|dropdown-menu)-(?:sm|md|lg|xl|xxl)-(?:left|right)$'),
    # responsive embeds, replaced by the ratio helpers in Bootstrap 5
    re.compile(r'^embed-responsive-'),
]

# Data attributes read by Bootstrap 4's JavaScript plugins. Bootstrap 5 only
# reads them with a data-bs- prefix and silently ignores the old names.
BOOTSTRAP4_DATA_ATTRIBUTES = [
    'toggle', 'target', 'dismiss', 'parent', 'ride', 'slide', 'slide-to', 'interval',
    'spy', 'offset', 'placement', 'trigger', 'boundary', 'reference', 'display',
]


class NewsTests(TestCase):
    """
    Test posting news and announcing appearances.

    News with an event date are events: they appear in the news box like any
    other, are listed on the events page as well, and drop out after their day.
    """

    @classmethod
    def setUpTestData(cls):
        """
        Post news of every kind once for all tests, dated relative to the frozen day

        Every date is given explicitly, as setUpTestData runs before the day is frozen.
        """
        cls.today = today = TODAY
        day = datetime.timedelta(days=1)
        cls.past = News.objects.create(
                title="Vergangenes Konzert", date=today - 30 * day, event_date=today - day)
        cls.soon = News.objects.create(
                title="Sommerkonzert", date=today - 20 * day, event_date=today + 7 * day,
                event_time=datetime.time(19, 30), location="Orangerie Darmstadt")
        cls.later = News.objects.create(
                title="Adventskonzert", date=today - 10 * day, event_date=today + 30 * day)
        cls.hidden = News.objects.create(
                title="Noch geheim", date=today - day, event_date=today + 14 * day,
                published=False)
        cls.scheduled = News.objects.create(title="Erst morgen", date=today + day)
        cls.scheduled_event = News.objects.create(
                title="Noch nicht angekündigt", date=today + day, event_date=today + 10 * day)
        cls.event_today = News.objects.create(
                title="Heute", date=today - 5 * day, event_date=today)
        cls.event_today_timed = News.objects.create(
                title="Heute mit Uhrzeit", date=today - 6 * day, event_date=today,
                event_time=datetime.time(18, 0))
        cls.announcement = News.objects.create(
                title="Neue Probenzeiten", date=today - 2 * day, text="Wir proben jetzt mittwochs.")
        cls.expired = News.objects.create(
                title="Probe fiel gestern aus", date=today - 3 * day, show_until=today - day)
        cls.last_day = News.objects.create(
                title="Probe fällt heute aus", date=today - 4 * day, show_until=today)

    def setUp(self):
        freeze_today(self, self.today)

    def test_current_selects_the_right_news(self):
        """
        Test whether current() skips past events, expired, unpublished and scheduled news
        """
        current = list(News.objects.current())

        self.assertIn(self.announcement, current, "An announcement is not shown")
        self.assertIn(self.event_today, current, "An appearance today is not shown")
        self.assertIn(self.last_day, current, "News are hidden on their last day")
        self.assertNotIn(self.past, current, "A past appearance is shown")
        self.assertNotIn(self.expired, current, "News are shown after their last day")
        self.assertNotIn(self.hidden, current, "Unpublished news are shown")
        self.assertNotIn(self.scheduled, current, "News are shown before their publication date")
        self.assertNotIn(self.scheduled_event, current,
                         "Events are shown before their publication date")
        # The checks above explain a failure; this one also catches anything unexpected
        self.assertCountEqual(current, [self.announcement, self.last_day, self.event_today,
                                        self.event_today_timed, self.soon, self.later])

    def test_upcoming_events_are_events_only(self):
        """
        Test whether upcoming_events() contains only current events, earliest first,
        with events of unknown time after the others of their day
        """
        self.assertEqual(list(News.objects.upcoming_events()),
                         [self.event_today_timed, self.event_today, self.soon, self.later])

    def test_validation(self):
        """
        Test whether event details without an event date, a show_until before the
        publication date or on an event, and a link that is not a web address are rejected
        """
        yesterday = self.today - datetime.timedelta(days=1)
        cases = [
            ('show_until on an event', 'show_until',
             News(title="Konzert", date=self.today, event_date=self.today, show_until=self.today)),
            ('location without event date', 'location',
             News(title="Meldung", location="St. Elisabeth")),
            ('time without event date', 'event_time',
             News(title="Meldung", event_time=datetime.time(19, 30))),
            ('show_until before publication', 'show_until',
             News(title="Meldung", date=self.today, show_until=yesterday)),
            ('link that is no web address', 'url',
             News(title="Meldung", url="javascript:alert(1)")),
        ]
        for case, field, news in cases:
            with self.subTest(case=case):
                with self.assertRaises(ValidationError) as raised:
                    news.full_clean()
                self.assertIn(field, raised.exception.message_dict)

    def test_valid_combinations(self):
        """
        Test whether an event may have a time and location, and news may be shown
        until their publication day only
        """
        cases = {
            'event details': News(title="Konzert", date=self.today,
                                  event_date=self.today, event_time=datetime.time(19, 30),
                                  location="St. Elisabeth"),
            'show_until on the publication day': News(title="Meldung", date=self.today,
                                                      show_until=self.today),
        }
        for case, news in cases.items():
            with self.subTest(case=case):
                news.full_clean()

    def test_str(self):
        """
        Test whether events are shown with their date and plain news by title only
        """
        self.assertEqual(str(self.announcement), "Neue Probenzeiten")
        # Spelled out rather than formatted like the model does, so the format is checked
        event = News(title="Sommerkonzert", event_date=datetime.date(2026, 6, 22))
        self.assertEqual(str(event), "22.06.2026 Sommerkonzert")

    def test_homepage_shows_the_latest_news(self):
        """
        Test whether the homepage shows the latest news of any kind, at most three
        """
        response = self.client.get(reverse('website:homepage'))

        # The counterpart of test_pages_work_without_any_news, so that its check of
        # the missing heading cannot pass merely because the heading changed
        self.assertContains(response, "<h2>Neuigkeiten</h2>", html=True)
        entry = news_entry(response.content.decode(), self.announcement.title)
        self.assertIsNotNone(entry, "The latest news are not listed")
        for text in ["Wir proben jetzt mittwochs.", date_format(self.announcement.date, "j. F Y")]:
            self.assertIn(text, entry, f"'{text}' is not shown with its news")
        self.assertEqual(list(response.context['news']),
                         [self.announcement, self.last_day, self.event_today])

    def test_homepage_shows_event_dates(self):
        """
        Test whether events in the news box show when they take place instead of
        when they were posted
        """
        response = self.client.get(reverse('website:homepage'))

        entry = news_entry(response.content.decode(), self.event_today.title)
        self.assertIsNotNone(entry, "The event is not listed")
        self.assertIn(date_format(self.event_today.event_date, "l, j. F Y"), entry)
        self.assertNotIn(date_format(self.event_today.date, "j. F Y"), entry)

    def test_news_link_opens_safely(self):
        """
        Test whether a news link opens in a new tab without giving it access to this one
        """
        # Without a date, as the default for it falls on the frozen day as well
        news = News.objects.create(title="Tickets", url="https://example.org/tickets")

        response = self.client.get(reverse('website:homepage'))

        entry = news_entry(response.content.decode(), news.title)
        self.assertIsNotNone(entry, "The news are not listed")
        link = find_tag(entry, r'<a\b[^>]*>')
        self.assertIsNotNone(link, "The news are not linked")
        self.assertEqual(attribute(link, 'href'), news.url)
        self.assertEqual(attribute(link, 'target'), '_blank')
        self.assertIn('noopener', (attribute(link, 'rel') or '').split())

    def test_events_page_announces_upcoming_events_only(self):
        """
        Test whether the events page lists the upcoming appearances, and nothing else
        """
        response = self.client.get(reverse('website:events'))

        self.assertContains(response, "Adventskonzert")
        # Time and location must be shown with their own event, not just somewhere
        entry = news_entry(response.content.decode(), self.soon.title)
        self.assertIsNotNone(entry, "The upcoming event is not listed")
        for text in [date_format(self.soon.event_date, "j. F Y"), "19:30", "Orangerie Darmstadt"]:
            self.assertIn(text, entry, f"'{text}' is not shown with its event")
        # Events stay listed on their own day, which the query alone does not show
        entry = news_entry(response.content.decode(), self.event_today_timed.title)
        self.assertIsNotNone(entry, "An event taking place today is not listed")
        self.assertIn("18:00", entry, "The time is not shown with today's event")
        entry = news_entry(response.content.decode(), self.event_today.title)
        self.assertIsNotNone(entry, "An event of unknown time taking place today is not listed")
        self.assertNotIn("Uhr", entry, "A time is shown for an event without one")
        # Past, unpublished and scheduled events, and news that are no events,
        # whether current, expired or scheduled
        for news in [self.past, self.hidden, self.scheduled_event,
                     self.announcement, self.last_day, self.expired, self.scheduled]:
            with self.subTest(news=news.title):
                self.assertNotContains(response, news.title)

    def test_events_page_describes_kinds_of_appearances(self):
        """
        Test whether the events page keeps describing the kinds of appearances
        """
        response = self.client.get(reverse('website:events'))

        for text in ["DA!CHOR Konzerte", "Kleinkunstabend", "Spendensingen", "Gottesdienste"]:
            self.assertContains(response, text)

    def test_pages_work_without_any_news(self):
        """
        Test whether both pages still work when nothing is announced
        """
        News.objects.all().delete()

        homepage = self.client.get(reverse('website:homepage'))
        self.assertFalse(homepage.context['news'])
        self.assertNotContains(homepage, "<h2>Neuigkeiten</h2>", html=True)

        events = self.client.get(reverse('website:events'))
        self.assertFalse(events.context['upcoming_events'])
        self.assertContains(events, "keine Termine")


class PageMetadataTests(MemberMixin, TestCase):
    """
    Test the title, description and canonical url each page declares in its head.

    Search engines and link previews read these; a page that loses them still
    renders perfectly well, so only checking the markup catches it.
    """

    def head(self, urlname, client=None):
        """
        Return title, description and canonical url of a page, unescaped
        """
        page = (client or self.client).get(reverse(urlname)).content.decode()
        title = re.search(r'<title>(.*?)</title>', page, re.S)
        description = find_tag_with(page, 'meta', name='description')
        canonical = find_tag_with(page, 'link', rel='canonical')
        return {
            'title': html_module.unescape(title.group(1).strip()) if title else None,
            'description': html_module.unescape(attribute(description, 'content'))
            if description else None,
            'canonical': html_module.unescape(attribute(canonical, 'href'))
            if canonical else None,
        }

    def test_pages_declare_title_and_description(self):
        """
        Test whether pages show their own title and description, and the homepage
        the bare site name as title
        """
        cases = [
            ('website:homepage', "DA!CHOR", HomepageView.page_description),
            ('website:about', "Über uns – DA!CHOR", AboutView.page_description),
            ('website:events', "Auftritte – DA!CHOR", EventsView.page_description),
            ('website:contact', "Kontakt und Impressum – DA!CHOR", ContactView.page_description),
            ('website:impress', "Kontakt und Impressum – DA!CHOR", ContactView.page_description),
            ('website:privacy', "Datenschutz – DA!CHOR", PrivacyView.page_description),
        ]
        self.assertCountEqual([urlname for urlname, _, _ in cases],
                              ['website:' + v for v in VIEWS], "Not every page is checked")
        for urlname, title, description in cases:
            with self.subTest(page=urlname):
                head = self.head(urlname)
                self.assertEqual(head['title'], title)
                self.assertEqual(head['description'], description)

    def test_canonical_url(self):
        """
        Test whether pages declare themselves canonical, except impress, which
        duplicates contact and so declares contact instead
        """
        cases = [('website:' + v, 'website:' + v) for v in VIEWS if v != 'impress']
        cases.append(('website:impress', 'website:contact'))
        for urlname, canonical in cases:
            with self.subTest(page=urlname):
                self.assertEqual(self.head(urlname)['canonical'],
                                 f"http://testserver{reverse(canonical)}")

    def test_internal_pages_declare_title_and_canonical_url(self):
        """
        Test whether the internal pages share the base template's head as well

        They set no title of their own, so they fall back to the bare site name.
        Should they get titles one day, this test has to expect them.
        """
        client = self.member_client(self.create_member())
        for urlname in ('internal:start', 'internal:profile-edit', 'internal:signup',
                        'internal:not-confirmed'):
            with self.subTest(page=urlname):
                head = self.head(urlname, client)
                self.assertEqual(head['title'], "DA!CHOR")
                self.assertEqual(head['canonical'], f"http://testserver{reverse(urlname)}")


class NavbarTests(MemberMixin, TestCase):
    """
    Test that the navbar highlights the section the visitor is in.
    """

    @staticmethod
    def highlighted(html):
        """
        Return all highlighted navbar links in a rendered page
        """
        return [tag for tag in tags(html, 'a')
                if {'nav-link', 'active'} <= set((attribute(tag, 'class') or '').split())]

    def active_links(self, client, urlname):
        """
        Return the targets of all highlighted navbar links on a page
        """
        html = client.get(reverse(urlname)).content.decode()
        return [attribute(tag, 'href') for tag in self.highlighted(html)]

    def test_current_section_is_highlighted(self):
        """
        Test whether exactly the entry of the current section is highlighted, the
        contact entry also for impress, and none on pages without an entry
        """
        cases = [
            ('website:homepage', [reverse('website:homepage')]),
            ('website:about', [reverse('website:about')]),
            ('website:events', [reverse('website:events')]),
            ('website:contact', [reverse('website:contact')]),
            ('website:impress', [reverse('website:contact')]),
            ('website:privacy', []),
        ]
        self.assertCountEqual([urlname for urlname, _ in cases],
                              ['website:' + v for v in VIEWS], "Not every page is checked")
        for urlname, expected in cases:
            with self.subTest(page=urlname):
                self.assertEqual(self.active_links(self.client, urlname), expected)

    # Every page of the internal area that renders the navbar
    INTERNAL_PAGES = ['internal:start', 'internal:profile-edit', 'internal:signup',
                      'internal:not-confirmed']

    def test_internal_section_is_highlighted(self):
        """
        Test whether the internal dropdown, and nothing else, is highlighted on
        every internal page

        The dropdown is told apart from the user menu, which is a dropdown as
        well, by the links it opens, rather than by its markup.
        """
        client = self.member_client(self.create_member())
        for urlname in self.INTERNAL_PAGES:
            with self.subTest(page=urlname):
                html = client.get(reverse(urlname)).content.decode()
                highlighted = self.highlighted(html)
                self.assertEqual(len(highlighted), 1,
                                 f"Not exactly one entry is highlighted: {highlighted}")
                self.assertIn('dropdown-toggle', attribute(highlighted[0], 'class').split(),
                              "The highlighted entry is not a dropdown")
                # The dropdown's menu follows its toggle within the same entry
                entry = html[html.index(highlighted[0]):]
                entry = entry[:entry.index('</li>')]
                self.assertIsNotNone(
                        find_tag_with(entry, 'a', href=reverse('internal:start')),
                        "The highlighted dropdown is not the internal area")

    def test_internal_pages_without_entry_for_anonymous_visitors(self):
        """
        Test whether the internal pages open to anyone highlight nothing for
        anonymous visitors, whose navbar has no internal entry
        """
        for urlname in ('internal:signup', 'internal:not-confirmed'):
            with self.subTest(page=urlname):
                self.assertEqual(self.active_links(self.client, urlname), [])


class SitemapTests(TestCase):
    """
    Test the sitemap offered to search engines.
    """

    def test_sitemap_lists_public_pages(self):
        """
        Test whether the sitemap lists the public pages via https, preferring the
        homepage and leaving out impress, which duplicates contact
        """
        response = self.client.get(reverse('sitemap'))

        self.assertEqual(response.status_code, 200)
        locations = [url['location'] for url in response.context['urlset']]
        expected = ['homepage', 'about', 'events', 'contact', 'privacy']
        self.assertEqual(locations,
                         [f"https://testserver{reverse('website:' + v)}" for v in expected])
        priorities = {url['location']: url['priority'] for url in response.context['urlset']}
        self.assertEqual(priorities[f"https://testserver{reverse('website:homepage')}"], '1.0')
        self.assertEqual(priorities[f"https://testserver{reverse('website:about')}"], '0.5')

    def test_sitemap_covers_every_page(self):
        """
        Test whether every public page is in the sitemap, except impress

        The expected list above is spelled out to check the order; this catches
        a page added to the urls but forgotten in the sitemap.
        """
        self.assertCountEqual(StaticViewSitemap().items(),
                              [v for v in VIEWS if v != 'impress'])

    def test_robots_txt(self):
        """
        Test whether robots.txt keeps crawlers out of the non-public areas and
        points them to the sitemap
        """
        response = self.client.get(reverse('robots'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'].split(';')[0], 'text/plain')
        lines = response.content.decode().splitlines()
        for path in ['/admin/', '/accounts/', '/intern/']:
            self.assertIn(f"Disallow: {path}", lines)
        # The scheme of the request, unlike the sitemap's locations, which are
        # always https; behind a proxy, SECURE_PROXY_SSL_HEADER makes this https too
        self.assertIn(f"Sitemap: http://testserver{reverse('sitemap')}", lines)
        secure = self.client.get(reverse('robots'), secure=True).content.decode()
        self.assertIn(f"Sitemap: https://testserver{reverse('sitemap')}", secure.splitlines())


class NewsAdminTests(MemberMixin, TestCase):
    """
    Test the admin pages the choir uses to post news.

    The admin configuration is declarative, so coverage counts it as tested on
    import; a wrong field name in list_display or fieldsets only fails on render.
    """

    def test_admin_pages_render(self):
        """
        Test whether the list, add and change pages of news open for an admin
        """
        freeze_today(self)
        news = News.objects.create(title="Sommerkonzert", event_date=TODAY,
                                   location="Orangerie Darmstadt")
        client = self.member_client(self.create_admin())

        responses = {}
        for name, args in [('changelist', []), ('add', []), ('change', [news.pk])]:
            with self.subTest(page=name):
                responses[name] = client.get(
                        reverse(f'admin:dachor_website_news_{name}', args=args))
                self.assertEqual(responses[name].status_code, 200)
        # The list must actually show the news, not just an empty table
        self.assertContains(responses['changelist'], "Orangerie Darmstadt")


class LayoutTests(MemberMixin, TestCase):
    """
    Test the markup shared by every page through the base template.

    These guard against silent breakage: a missing viewport tag or a leftover
    Bootstrap 4 class renders perfectly well and still answers 200, it just
    stops doing anything, so checking that a page loads cannot catch it.
    """

    @classmethod
    def setUpTestData(cls):
        """
        Load every page once, as seen by an anonymous and by a logged in visitor.

        The navbar renders differently for the two, so checking only one of them
        leaves half of the shared markup untested. The internal area and the login
        share the base template, so they are checked as well, and a plain news item
        and an event are posted so the news list is part of the markup too. The
        checks below only read the markup, so all of them share these pages
        instead of loading their own.
        """
        # The pages are loaded on the same frozen day as in the other tests
        cls.enterClassContext(frozen_today())
        News.objects.create(title="Neue Probenzeiten", text="Wir proben jetzt mittwochs.",
                            url="https://example.org/",
                            show_until=TODAY + datetime.timedelta(days=7))
        News.objects.create(title="Sommerkonzert",
                            event_date=TODAY + datetime.timedelta(days=7),
                            event_time=datetime.time(19, 30), location="Orangerie Darmstadt")

        public = [reverse('website:' + v) for v in VIEWS] + [reverse('internal:not-confirmed')]
        # A crashing view must answer 500 rather than raise, as the clients
        # would by default, so that test_pages_load can report it
        visits = [
            (Client(raise_request_exception=False), 'anonymous',
             public + [reverse('login'), reverse('internal:signup')]),
            (cls.member_client(cls.create_member(), raise_request_exception=False), 'logged in',
             public + [reverse('internal:start'), reverse('internal:profile-edit')]),
        ]

        # A page that fails to load is reported by test_pages_load rather than
        # raised here, where it would show up as an error of the whole class
        cls.statuses = []
        cls.pages = []
        for client, role, urls in visits:
            for url in urls:
                response = client.get(url)
                page = f"{url} ({role})"
                cls.statuses.append((page, response.status_code))
                if response.status_code == 200:
                    cls.pages.append((page, response.content.decode()))

    def test_pages_load(self):
        """
        Test whether every page opens without an error
        """
        for page, status in self.statuses:
            with self.subTest(page=page):
                self.assertEqual(status, 200, f"Loading {page} answered {status}")

    def test_viewport_is_declared(self):
        """
        Test whether pages declare a viewport, without which Bootstrap's
        responsive grid never engages and phones render the desktop layout
        """
        for page, html in self.pages:
            with self.subTest(page=page):
                viewport = find_tag_with(html, 'meta', name='viewport')
                self.assertIsNotNone(viewport, f"Page {page} declares no viewport")
                self.assertIn('width=device-width', viewport,
                              f"Page {page} does not scale to the device width")

    def test_no_deprecated_bootstrap_classes(self):
        """
        Test whether pages are free of Bootstrap classes that no longer do anything
        """
        for page, html in self.pages:
            with self.subTest(page=page):
                classes = css_classes(html)
                self.assertTrue(classes, f"No classes found on {page}, so nothing is checked")
                deprecated = (classes & DEPRECATED_BOOTSTRAP_CLASSES) | {
                    css_class for css_class in classes
                    if any(pattern.match(css_class) for pattern in DEPRECATED_BOOTSTRAP_PATTERNS)
                }
                self.assertEqual(deprecated, set(),
                                 f"Page {page} uses removed or deprecated Bootstrap classes: "
                                 f"{', '.join(sorted(deprecated))}")

    def test_interactive_elements_use_bootstrap5_attributes(self):
        """
        Test whether collapse and dropdown controls carry the data-bs-* attributes

        Bootstrap 5 renamed these from data-*. The old ones are simply ignored,
        leaving the mobile navigation and the dropdowns permanently shut.
        """
        for page, html in self.pages:
            with self.subTest(page=page):
                old = re.findall(rf'\sdata-({"|".join(BOOTSTRAP4_DATA_ATTRIBUTES)})\s*=', html)
                self.assertEqual(old, [], f"Page {page} uses Bootstrap 4 data attributes")

                toggler = find_tag(html, r'<button[^>]*navbar-toggler[^>]*>')
                self.assertIsNotNone(toggler, f"Page {page} has no navbar toggle button")
                self.assertEqual(attribute(toggler, 'data-bs-toggle'), 'collapse',
                                 f"Navbar toggle on {page} is not wired up to Bootstrap")

                for dropdown in re.findall(
                        r'<[^>]*(?<![\w-])dropdown-toggle(?![\w-])[^>]*>', html):
                    self.assertEqual(attribute(dropdown, 'data-bs-toggle'), 'dropdown',
                                     f"Dropdown on {page} is not wired up to Bootstrap: "
                                     f"{dropdown}")

        # The logged in navbar has dropdowns, so the loop above cannot pass vacuously
        self.assertTrue(any('dropdown-toggle' in html for _, html in self.pages),
                        "No page renders a dropdown to check")


class ImageTemplateTests(TestCase):
    """
    Tests for the template rendering an image together with its photographer
    """
    TEMPLATE = "dachor_website/image.html"

    def render(self, **context):
        """ Render the image template for the group photo, with any further context given
        """
        return render_to_string(self.TEMPLATE, {'src': "img/dachor-2018.jpg",
                                                'alt': "DA!CHOR 2018", **context})

    @staticmethod
    def caption(html):
        """ Return the text of the rendered caption with whitespace collapsed, or None
        """
        match = re.search(r'<figcaption[^>]*>(.*?)</figcaption>', html, re.S)
        return " ".join(match.group(1).split()) if match else None

    def test_image(self):
        """
        Test whether the image is rendered from the static files with its attributes
        """
        html = self.render(width=519, height=346)

        image = find_tag_with(html, 'img', src=static("img/dachor-2018.jpg"))
        self.assertIsNotNone(image, "The image is not rendered")
        self.assertEqual(attribute(image, 'alt'), "DA!CHOR 2018")
        self.assertEqual(attribute(image, 'width'), "519")
        self.assertEqual(attribute(image, 'height'), "346")
        self.assertIn('img-fluid', attribute(image, 'class').split())

    def test_no_caption_without_information(self):
        """
        Test whether no empty caption is shown for an image without photographer information
        """
        html = self.render()

        self.assertIsNone(self.caption(html))
        image = find_tag(html, r'<img[^>]*>')
        self.assertIsNone(attribute(image, 'width'))
        self.assertIsNone(attribute(image, 'height'))

    def test_caption(self):
        """
        Test whether the caption names who took the image and when, with either one missing
        """
        cases = [
            ({'photographer': "Erika Mustermann", 'taken': "Mai 2018"},
             "Foto: Erika Mustermann, Mai 2018"),
            ({'photographer': "Erika Mustermann"}, "Foto: Erika Mustermann"),
            ({'taken': "Mai 2018"}, "Foto: Mai 2018"),
        ]
        for context, expected in cases:
            with self.subTest(**context):
                self.assertEqual(self.caption(self.render(**context)), expected)

    def test_caption_is_escaped(self):
        """
        Test whether the photographer information cannot inject markup
        """
        html = self.render(photographer="<script>alert(1)</script>")

        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_homepage_uses_template(self):
        """
        Test whether the photo on the homepage is rendered by the image template, with
        its photographer
        """
        response = self.client.get(reverse('website:homepage'))

        self.assertTemplateUsed(response, self.TEMPLATE)
        self.assertIsNotNone(find_tag_with(response.content.decode(), 'img',
                                           src=static("img/dachor-2018.jpg")))
        self.assertEqual(self.caption(response.content.decode()), "Foto: Jörn Tilmanns, 2018")
