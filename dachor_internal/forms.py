""" Forms for signing up and editing the profile in the internal area
"""
from betterforms.multiform import MultiModelForm
from django.contrib.auth.forms import UserCreationForm
from django.forms import ModelForm, TextInput

from dachor_internal.models import Profile


class DateInput(TextInput):
    """ Text input rendered as a native HTML date picker
    """
    input_type = 'date'


class UserForm(UserCreationForm):
    """
    User creation form that also asks for name and email

    Email and first name are required, unlike in the default form.
    """
    class Meta(UserCreationForm.Meta):
        fields = ['email', 'first_name', 'last_name', 'username']

    def __init__(self, *args, **kwargs):
        super(UserForm, self).__init__(*args, **kwargs)
        self.fields['email'].required = True
        self.fields['first_name'].required = True


class ProfileForm(ModelForm):
    """ Form for the profile fields a user can edit themselves
    """
    class Meta:
        model = Profile
        fields = ['birthday', 'voice']

    def __init__(self, *args, **kwargs):
        super(ProfileForm, self).__init__(*args, **kwargs)
        self.fields['birthday'].widget = DateInput()


class SignupForm(MultiModelForm):
    """
    Combined signup form for a new user and their profile

    Users created through this form are inactive until an admin activates them.
    """
    form_classes = {
        'user': UserForm,
        'profile': ProfileForm
    }

    def save(self, commit=True):
        objects = super(SignupForm, self).save(commit=False)

        if commit:
            user = objects['user']
            user.is_active = False
            user.save()
            profile = objects['profile']
            profile.user = user
            profile.save()

        return objects
