""" Sitemaps for the public website
"""
from django.contrib.sitemaps import Sitemap
from django.urls import reverse


class StaticViewSitemap(Sitemap):
    """
    Sitemap over the public pages.

    The site has no models to enumerate, so the url names are listed directly.
    impress is left out on purpose: it renders the same page as contact, which
    is the url both of them declare as canonical.
    """
    changefreq = 'monthly'
    protocol = 'https'

    def items(self):
        return ['homepage', 'about', 'events', 'contact', 'privacy']

    def location(self, item):
        return reverse('website:%s' % item)

    def priority(self, item):
        """ Rank the homepage above all other pages
        """
        return 1.0 if item == 'homepage' else 0.5
