""" Views for the public website
"""
from django.urls import reverse
from django.views.generic import TemplateView

from dachor_website.models import News


class NavbarHighlightMixin:  # pylint: disable=too-few-public-methods
    """
    Highlight the current entry in the navbar and supply the page metadata.

    Subclasses set page_title and page_description to give the page its own
    title and search engine description. canonical_urlname is only needed where
    a page is reachable under more than one url.
    """
    page_title = None
    page_description = None
    canonical_urlname = None

    def get_context_data(self, **kwargs):
        """ Add the navbar highlight, page metadata and canonical url to the context
        """
        context = super().get_context_data(**kwargs)
        context[self.navbar_active] = 'active'
        context['page_title'] = self.page_title
        context['page_description'] = self.page_description
        path = reverse(self.canonical_urlname) if self.canonical_urlname else self.request.path
        context['canonical_url'] = self.request.build_absolute_uri(path)
        return context


class HomepageView(NavbarHighlightMixin, TemplateView):
    """ Homepage of the choir
    """
    template_name = 'dachor_website/homepage.html'
    navbar_active = 'homepage'
    page_description = (
        'Der DA!CHOR ist ein bunter, offener Chor aus Darmstadt. Wir proben dienstagabends '
        'in der Stadtmitte und singen Stücke aus vielen Stilrichtungen. Neue Stimmen sind '
        'willkommen.')

    def get_context_data(self, **kwargs):
        """ Add the three latest current news of any kind to the context
        """
        context = super().get_context_data(**kwargs)
        context['news'] = News.objects.current()[:3]
        return context


class AboutView(NavbarHighlightMixin, TemplateView):
    """ Page introducing the choir
    """
    template_name = 'dachor_website/about.html'
    navbar_active = 'about'
    page_title = 'Über uns'
    page_description = (
        'Der DA!CHOR besteht seit 2010: bunt, offen und jung(geblieben). Wer wir sind, wie '
        'wir proben und warum wir uns über neue Mitsingende freuen.')


class ContactView(NavbarHighlightMixin, TemplateView):
    """ Contact page, which also serves as the legal notice (Impressum)
    """
    template_name = 'dachor_website/contact.html'
    navbar_active = 'contact'
    canonical_urlname = 'website:contact'
    page_title = 'Kontakt und Impressum'
    page_description = 'Kontakt zum DA!CHOR Darmstadt und das Impressum nach § 5 DDG.'


class EventsView(NavbarHighlightMixin, TemplateView):
    """ Page listing the choir's performances
    """
    template_name = 'dachor_website/events.html'
    navbar_active = 'events'
    page_title = 'Auftritte'
    page_description = (
        'Konzerte, Kleinkunstabende, Spendensingen und weitere Auftritte des DA!CHOR '
        'Darmstadt.')

    def get_context_data(self, **kwargs):
        """ Add the upcoming events to the context
        """
        context = super().get_context_data(**kwargs)
        context['upcoming_events'] = News.objects.upcoming_events()
        return context


class PrivacyView(NavbarHighlightMixin, TemplateView):
    """ Privacy policy page
    """
    template_name = 'dachor_website/privacy.html'
    navbar_active = 'privacy'
    page_title = 'Datenschutz'
    page_description = (
        'Datenschutzerklärung des DA!CHOR Darmstadt: welche Daten wir verarbeiten und '
        'welche Rechte Sie haben.')
