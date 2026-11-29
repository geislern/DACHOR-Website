"""
This is the settings file used in production.
First, it imports all default settings, then overrides respective ones.
Secrets are stored in and imported from an additional file, not set under version control.
"""

import dachor.settings_secrets as secrets  # pylint: disable=import-error,no-name-in-module

# noinspection PyUnresolvedReferences
from dachor.settings import *  # pylint: disable=wildcard-import,unused-wildcard-import

### SECURITY ###

DEBUG = False

ALLOWED_HOSTS = secrets.HOSTS

SECRET_KEY = secrets.SECRET_KEY

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# HTTP Strict Transport Security: tell browsers to reach this site over HTTPS
# only, for a year. Subdomains are deliberately not included, so that other
# services on subdomains are not forced onto HTTPS. Preloading is deliberately
# not enabled either: it is submitted to browser preload lists and is slow and
# painful to undo.
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_PRELOAD = False

# The HTTP to HTTPS redirect is handled by Apache in front of uwsgi, which is
# the alternative security.W008 itself suggests, so SECURE_SSL_REDIRECT stays
# off here. Leaving it on would also require telling Django how the proxy
# signals the original scheme (SECURE_PROXY_SSL_HEADER), otherwise Django never
# sees a secure request and redirects to itself indefinitely.

# Deploy check warnings about the deliberate choices above
SILENCED_SYSTEM_CHECKS = [
    'security.W005',  # HSTS without subdomains
    'security.W008',  # HTTPS redirect left to Apache
    'security.W021',  # HSTS without preloading
]

### DATABASE ###

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        # Optional in settings_secrets. Note that the client library turns
        # 'localhost' into a unix socket connection, use '127.0.0.1' for TCP.
        'HOST': getattr(secrets, 'DB_HOST', 'localhost'),
        'NAME': secrets.DB_NAME,
        'USER': secrets.DB_USER,
        'PASSWORD': secrets.DB_PASSWORD,
        'OPTIONS': {
            'init_command': "SET sql_mode='STRICT_TRANS_TABLES'"
        }
    }
}

# TODO: caching

### EMAILS ###
SEND_MAILS = True

# Addresses of all admins of this instance that will receive mail notifications
ADMIN_MAILS = secrets.MAIL_ADMINS

# Address to send from
SERVER_EMAIL = secrets.MAIL_SERVER_ADDRESS
DEFAULT_FROM_EMAIL = SERVER_EMAIL

# SMTP server details. OPTIONS is handed to the backend as keyword arguments,
# so the keys are the backend's own argument names, not the old setting names.
MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.smtp.EmailBackend',
        'OPTIONS': {
            'host': secrets.MAIL_HOST,
            'port': secrets.MAIL_PORT,
            'username': secrets.MAIL_HOST_USER,
            'password': secrets.MAIL_HOST_PASSWORD,
            'use_tls': secrets.MAIL_USE_TLS,
            # Seconds. Without a timeout, a hanging mail server would also hang
            # the signup request that triggered the notification mail.
            'timeout': 10,
        },
    },
}
