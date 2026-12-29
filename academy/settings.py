import os
from pathlib import Path

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


DEBUG = os.getenv("DEV") == "1"
SECRET_KEY = os.getenv("SECRET_KEY") or (
    "development-only" if DEBUG else os.environ["SECRET_KEY"]
)
ALLOWED_HOSTS = os.getenv("HOSTS", "localhost,127.0.0.1,testserver").split(",")


# Application definition

INSTALLED_APPS = [
    "unfold",
    "school",
    "axes",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "school.security.guardrails",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "school.office_language.admin_language",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "academy.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "academy.wsgi.application"


# Database
# https://docs.djangoproject.com/en/5.2/ref/settings/#databases

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}


# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/

LANGUAGE_CODE = "fr"
LANGUAGES = [("fr", "Français"), ("ar", "العربية")]
LANGUAGE_COOKIE_NAME = "minaret_admin_language"
LANGUAGE_COOKIE_PATH = "/admin/"

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.2/howto/static-files/


# Default primary key field type
# https://docs.djangoproject.com/en/5.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "assets"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"
if (not DEBUG or os.getenv("PGDATABASE")) and os.getenv("CF_ACADEMY") != "1":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["PGDATABASE"],
        }
    }
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AXES_FAILURE_LIMIT = 6
AXES_COOLOFF_TIME = 1
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 0 if DEBUG else 31536000
if os.getenv("TRUST_PROXY") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
DATA_UPLOAD_MAX_MEMORY_SIZE = 300000
# Never accept an unverified public complaint in production. Keys are runtime secrets.
FEEDBACK_TURNSTILE_REQUIRED = not DEBUG
FEEDBACK_TURNSTILE_EDGE = os.getenv("CF_ACADEMY") == "1"
FEEDBACK_TURNSTILE_SITE_KEY = os.getenv("FEEDBACK_TURNSTILE_SITE_KEY", "").strip()
FEEDBACK_TURNSTILE_SECRET_KEY = os.getenv("FEEDBACK_TURNSTILE_SECRET_KEY", "").strip()
UNFOLD = {
    "SITE_TITLE": "Minaret",
    "SITE_HEADER": "Minaret LANGUES",
    "THEME": "light",
    "SIDEBAR": {"show_all_applications": False, "show_search": False, "navigation": "school.navigation.sidebar"},
    "STYLES": ["school.navigation.stylesheet"],
    "SCRIPTS": ["school.navigation.clocks", "school.navigation.records"],
    "DASHBOARD_CALLBACK": "school.admin.dashboard",
}

SECURE_HSTS_INCLUDE_SUBDOMAINS = os.getenv("HSTS_SUBDOMAINS") == "1"
SECURE_HSTS_PRELOAD = os.getenv("HSTS_PRELOAD") == "1"
SESSION_COOKIE_AGE = 8 * 3600
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SECURE_REFERRER_POLICY = "same-origin"
UNFOLD["SITE_LOGO"] = "school.navigation.logo"
UNFOLD["COLORS"] = {
    "primary": {
        str(k): v
        for k, v in zip(
            [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950],
            [
                "#f0f7ff",
                "#deedfa",
                "#c2ddf4",
                "#99c6e8",
                "#64a6d8",
                "#387fb4",
                "#225c8a",
                "#19466c",
                "#143856",
                "#0c2848",
                "#081a2f",
            ],
        )
    }
}

if os.getenv("CF_ACADEMY") == "1":
    if "www.minaretclass.com" not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append("www.minaretclass.com")
    from .cloud import database

    DATABASES = {"default": database(os.environ["DATABASE_URL"])}
    MIDDLEWARE.insert(0, "academy.cloud.Edge")

# Use the same manifest for collectstatic in Docker and for live requests.
if os.getenv("CF_ACADEMY") == "1" or os.getenv("BUILD_STATIC") == "1":
    STORAGES = {
        "default": {
            "BACKEND": "academy.cloud.Images" if os.getenv("CF_ACADEMY") == "1"
            else "django.core.files.storage.FileSystemStorage"
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        },
    }
