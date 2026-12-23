from django.conf import settings
from django.utils.module_loading import import_string


def get_storage():
    return import_string(settings.REPORT_STORAGE)()


def get_ocr():
    return import_string(settings.OCR_ENGINE)()


def get_his():
    return import_string(settings.HIS_ADAPTER)()
