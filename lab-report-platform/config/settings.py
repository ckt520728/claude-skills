import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
env = os.environ.get


def flag(name):
    return env(name, "0") == "1"


SECRET_KEY = os.environ["SECRET_KEY"]
FIELD_KEY = os.environ["FIELD_KEY"]  # 加密驗證器金鑰用
DEBUG = False
ALLOWED_HOSTS = env("ALLOWED_HOSTS", "localhost").split(",")
HTTPS = flag("HTTPS")
DEMO_MODE = flag("DEMO_MODE")
TRIAL_MODE = flag("TRIAL_MODE")  # 對外試用:每頁提醒勿輸入真實資料,並開放「回報問題」
if DEMO_MODE and TRIAL_MODE:
    raise RuntimeError("TRIAL_MODE 不可與 DEMO_MODE 同時開啟,否則展示帳號會暴露在網路上。")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "core",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "core.middleware.Sessions",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.GuardMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "core.context.site",
    ]},
}]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "HOST": env("DB_HOST", "db"),
    "NAME": env("DB_NAME", "lab"),
    "USER": env("DB_USER", "lab_app"),
    "PASSWORD": env("DB_PASSWORD", ""),
    "CONN_MAX_AGE": 60,
}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "core.User"
AUTHENTICATION_BACKENDS = ["core.auth.Backend"]
LOGIN_URL = "login"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "core.auth.CommonPassword"},
    {"NAME": "core.auth.NoNationalIdValidator"},
]
TEMP_PASSWORD_DAYS = 7
LOCK_AFTER = 5
LOCK_MINUTES = 15

SESSION_COOKIE_AGE = 15 * 60  # 閒置 15 分鐘
MAX_DEVICES = int(env("MAX_DEVICES", "2"))  # 同一帳號可同時登入的裝置數
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = HTTPS
CSRF_FAILURE_VIEW = "core.views.csrf_failure"
SECURE_SSL_REDIRECT = HTTPS
SECURE_HSTS_SECONDS = 31536000 if HTTPS else 0
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "SAMEORIGIN"
TRUSTED_PROXY = flag("TRUSTED_PROXY")
if TRUSTED_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS if h != "*"] if HTTPS else []

# internal / external 是展示用的固定值;auto 依 INTERNAL_NETWORKS 判斷來源位址
NETWORK_MODE = env("NETWORK_MODE", "auto")
INTERNAL_NETWORKS = [n for n in env("INTERNAL_NETWORKS", "").split(",") if n]

# 可替換的元件
REPORT_STORAGE = env("REPORT_STORAGE", "core.adapters.storage.LocalStorage")
OCR_ENGINE = env("OCR_ENGINE", "core.adapters.ocr.TesseractEngine")
HIS_ADAPTER = env("HIS_ADAPTER", "core.adapters.his.SimulatedReceiver")
DATA_DIR = Path(env("DATA_DIR", "/data"))
MAX_UPLOAD_MB = 20
MAX_PHOTOS = 20
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_PERMISSIONS = 0o600

LANGUAGE_CODE = "zh-hant"
TIME_ZONE = "Asia/Taipei"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = env("STATIC_ROOT", "/staticfiles")
STATICFILES_DIRS = [BASE_DIR / "static"]

LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "formatters": {"safe": {"()": "core.logs.SafeFormatter", "format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "safe"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {"django": {"handlers": ["console"], "level": "WARNING", "propagate": False}},
}
