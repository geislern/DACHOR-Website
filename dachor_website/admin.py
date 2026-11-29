""" Django admin configuration for the public website
"""
from django.contrib import admin

from .models import News


@admin.register(News)
class NewsAdmin(admin.ModelAdmin):
    """
    Let the choir post news and announce appearances without a deployment
    """
    list_display = ('title', 'date', 'show_until', 'event_date', 'location', 'published')
    list_filter = ('published',)
    search_fields = ('title', 'text', 'location')
    date_hierarchy = 'date'
    fieldsets = (
        (None, {'fields': ('title', 'date', 'show_until', 'text', 'url', 'published')}),
        ("Auftritt", {'fields': ('event_date', 'event_time', 'location'),
                      'description': "Nur für Auftritte, sonst leer lassen."}),
    )
