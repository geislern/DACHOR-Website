""" Django admin configuration for the internal area
"""
import datetime

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db.models import Q
from django.utils import timezone

from .models import celebrated_dates, Profile


class ProfileInline(admin.StackedInline):
    """ Embedded/Inline version of django admin for Profile fields
    """
    model = Profile
    can_delete = False


class UpcomingBirthdayFilter(admin.SimpleListFilter):
    """ Filter users by an upcoming birthday

    "Morgen" lists the users notify_birthdays mails about, so the admins can see
    them even if that mail failed (apart from inactive users, which the mail skips).
    """
    title = "Geburtstag"
    parameter_name = 'birthday_within'

    def lookups(self, request, model_admin):
        return [('1', "Morgen"), ('7', "In den nächsten 7 Tagen")]

    def queryset(self, request, queryset):
        if self.value() not in ('1', '7'):
            return queryset
        today = timezone.localdate()
        matches = Q()
        for offset in range(1, int(self.value()) + 1):
            for month, day in celebrated_dates(today + datetime.timedelta(days=offset)):
                matches |= Q(profile__birthday__month=month, profile__birthday__day=day)
        return queryset.filter(matches)


class UserAdmin(BaseUserAdmin):
    """ Adapt default django user admin view to include the fields from Profile

    The list shows whether a user is active and their birthday, so that pending
    signups and upcoming birthdays can be found even if the admin mail failed.
    """
    inlines = (ProfileInline,)
    list_display = BaseUserAdmin.list_display + ('is_active', 'birthday')
    list_filter = BaseUserAdmin.list_filter + (UpcomingBirthdayFilter,)
    list_select_related = ('profile',)

    @admin.display(description="Geburtstag", ordering='profile__birthday')
    def birthday(self, user):
        """ Return the user's birthday, if a profile with one exists
        """
        # A missing profile raises a subclass of AttributeError
        profile = getattr(user, 'profile', None)
        return profile.birthday if profile else None


# Re-register UserAdmin with our custom version
User = get_user_model()
admin.site.unregister(User)
admin.site.register(User, UserAdmin)
