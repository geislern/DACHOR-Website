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
        """ Url names of the pages listed in the sitemap
        """
        return ['homepage', 'about', 'events', 'contact', 'privacy']

    def location(self, item):
        """ Resolve a url name to its path
        """
        return reverse(f'website:{item}')

    def priority(self, item):
        """ Rank the homepage above all other pages
        """
        return 1.0 if item == 'homepage' else 0.5
