""" Views for the internal area
"""
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, FormView, TemplateView

from dachor_internal.forms import ProfileForm, SignupForm
from dachor_website.views import NavbarHighlightMixin


class StartView(NavbarHighlightMixin, LoginRequiredMixin, TemplateView):
    """ Start page of the internal area, only for logged in users
    """
    template_name = 'dachor_internal/index.html'
    navbar_active = 'internal'


class NotConfirmedView(NavbarHighlightMixin, TemplateView):
    """ Page shown after signup while the account awaits activation by an admin
    """
    template_name = 'dachor_internal/not_confirmed.html'
    navbar_active = 'internal'


class SignupView(NavbarHighlightMixin, CreateView):
    """ Signup page that creates an inactive user together with their profile
    """
    form_class = SignupForm
    template_name = 'dachor_internal/signup.html'
    success_url = reverse_lazy('internal:not-confirmed')
    navbar_active = 'internal'


class ProfileEditView(NavbarHighlightMixin, LoginRequiredMixin, FormView):
    """ Page where the logged in user edits their own profile

    Anonymous visitors are sent to the login, as they have no profile to edit.
    """
    form_class = ProfileForm
    template_name = 'dachor_internal/edit_profile.html'
    success_url = reverse_lazy('internal:profile-edit')
    navbar_active = 'internal'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs.update(instance=self.request.user.profile)
        return kwargs

    def form_valid(self, form):
        form.save()
        messages.add_message(self.request, messages.SUCCESS, "Informationen aktualisiert")
        return super().form_valid(form)
