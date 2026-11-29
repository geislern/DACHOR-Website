""" Test runner for the project's test suites
"""
from django.test.runner import DiscoverRunner
from django.test.utils import override_settings


class TestRunner(DiscoverRunner):
    """
    Run the tests with a fast password hasher.

    The default hasher is deliberately slow, which every test that creates a
    user or logs one in pays for. The tests do not depend on the hasher, and
    the setting only applies while the tests run, never to the site itself.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._fast_hashing = override_settings(
                PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        self._fast_hashing.enable()

    def teardown_test_environment(self, **kwargs):
        self._fast_hashing.disable()
        super().teardown_test_environment(**kwargs)
