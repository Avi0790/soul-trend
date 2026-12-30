import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

load_dotenv()  # Load variables from .env if present

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes")


SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', 'dev-only-insecure-key-change-me')
DEBUG = env_bool('DEBUG', True)
ALLOWED_HOSTS = [h.strip() for h in os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h.strip()]
if os.getenv('RENDER_EXTERNAL_HOSTNAME'):
    ALLOWED_HOSTS.append(os.environ['RENDER_EXTERNAL_HOSTNAME'])

if not DEBUG and SECRET_KEY.startswith('dev-only'):
    raise RuntimeError("Set DJANGO_SECRET_KEY when DEBUG is off.")

INSTALLED_APPS = [
    'config.apps.StoreAdminConfig',  # the Django admin, see config/admin.py
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    'axes',  # locks out repeated wrong passwords
    'django_otp',  # authenticator-app codes for the admin
    'django_otp.plugins.otp_totp',

    'main',
    'accounts',
    'store',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'config.security.SecurityHeadersMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # serves static files in production
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django_otp.middleware.OTPMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'axes.middleware.AxesMiddleware',  # has to be last
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'store.context_processors.cart_count',
                'store.context_processors.promotion',
                'store.context_processors.nav_categories',
                'store.context_processors.store_details',
            ],
            'builtins': ['store.templatetags.money', 'store.templatetags.swatch'],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# PostgreSQL when DATABASE_URL is set (use it for real orders), SQLite otherwise.
if os.getenv('DATABASE_URL'):
    DATABASES = {'default': dj_database_url.parse(os.environ['DATABASE_URL'], conn_max_age=60, conn_health_checks=True)}
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
            # SQLite ignores row locks, so take the write lock up front: two checkouts can't read the same stock
            'OPTIONS': {'transaction_mode': 'IMMEDIATE', 'timeout': 20},
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

AUTHENTICATION_BACKENDS = [
    'axes.backends.AxesStandaloneBackend',
    'django.contrib.auth.backends.ModelBackend',
]

# Five wrong passwords for one username from one address: locked for 15 minutes (shop and admin logins)
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = [['username', 'ip_address']]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = 'accounts/locked.html'
AXES_CLIENT_IP_CALLABLE = 'config.security.client_ip'

# How many proxies sit in front of the app. Without this, every visitor behind a proxy looks like one address.
TRUSTED_PROXIES = int(os.getenv('TRUSTED_PROXIES', '1' if os.getenv('RENDER') else '0'))

# Set to True after running: python manage.py admin_2fa <username>
ADMIN_REQUIRE_2FA = env_bool('ADMIN_REQUIRE_2FA', False)

# Password-reset emails. Without EMAIL_HOST they are printed in the terminal.
EMAIL_HOST = os.getenv('EMAIL_HOST', '')
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend' if EMAIL_HOST else 'django.core.mail.backends.console.EmailBackend'
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', True)
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'Soul Trend <noreply@localhost>')
PASSWORD_RESET_TIMEOUT = 60 * 60  # links work for one hour

# Shown in the footer. DEMO_STORE also shows the notice that no real orders are shipped.
DEMO_STORE = env_bool('DEMO_STORE', True)
SUPPORT_PHONE = os.getenv('SUPPORT_PHONE', '+977 9703723253')
SUPPORT_EMAIL = os.getenv('SUPPORT_EMAIL', '')

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kathmandu'
USE_I18N = True
USE_TZ = True

# Static files and media
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
SERVE_MEDIA = env_bool('SERVE_MEDIA', False)

# Django 5.1+ uses STORAGES (the old STATICFILES_STORAGE setting is ignored).
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage' if DEBUG
        else 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'home'

# Online payments (Nepal). Leave a secret key empty to hide that option at checkout.
# The defaults point at the sandboxes; set the live URLs and keys when you go live.
KHALTI_SECRET_KEY = os.getenv('KHALTI_SECRET_KEY', '')
KHALTI_API_URL = os.getenv('KHALTI_API_URL', 'https://dev.khalti.com/api/v2/')

ESEWA_SECRET_KEY = os.getenv('ESEWA_SECRET_KEY', '')
ESEWA_PRODUCT_CODE = os.getenv('ESEWA_PRODUCT_CODE', 'EPAYTEST')
ESEWA_FORM_URL = os.getenv('ESEWA_FORM_URL', 'https://rc-epay.esewa.com.np/api/epay/main/v2/form')
ESEWA_STATUS_URL = os.getenv('ESEWA_STATUS_URL', 'https://rc.esewa.com.np/api/epay/transaction/status/')

CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv('CSRF_TRUSTED_ORIGINS', 'http://localhost:8000').split(',') if o.strip()]
if os.getenv('RENDER_EXTERNAL_URL'):
    CSRF_TRUSTED_ORIGINS.append(os.environ['RENDER_EXTERNAL_URL'])

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', True)
    # Browsers remember to use HTTPS for 30 days. Raise it once the site has run on its final domain for a while.
    SECURE_HSTS_SECONDS = int(os.getenv('SECURE_HSTS_SECONDS', str(60 * 60 * 24 * 30)))

STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
LIVE_PAYMENTS = env_bool("LIVE_PAYMENTS", False)
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", str(MEDIA_ROOT)))

if LIVE_PAYMENTS and (DEBUG or DEMO_STORE or not SECURE_SSL_REDIRECT):
    raise RuntimeError("Live payments require HTTPS and both DEBUG and DEMO_STORE off.")
if not DEMO_STORE and not LIVE_PAYMENTS and any([STRIPE_SECRET_KEY, KHALTI_SECRET_KEY, ESEWA_SECRET_KEY]):
    raise RuntimeError("Remove sandbox keys before accepting real orders.")

if not DEMO_STORE and DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise RuntimeError("Use PostgreSQL for real orders so inventory row locks work.")
