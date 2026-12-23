"""檢查上傳檔案、處理照片、擷取病患資料。不辨識檢驗數值。"""
import hashlib
import io
import re
import unicodedata
from datetime import date

import cv2
import numpy as np
from django.conf import settings
from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener
from pypdf import PdfReader

from .adapters import get_ocr

register_heif_opener()
Image.MAX_IMAGE_PIXELS = 80_000_000
# MPO:部分手機拍的 JPG 內含多張影像,只取第一張
IMAGE_TYPES = {"JPEG": ("image/jpeg", {"jpg", "jpeg"}), "MPO": ("image/jpeg", {"jpg", "jpeg"}), "PNG": ("image/png", {"png"}),
               "HEIF": ("image/heic", {"heic", "heif"})}


class BadFile(Exception):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def inspect(upload):
    """依實際內容判斷類型,且須與副檔名一致。回傳 (資料, content_type)。"""
    label = "其中一個檔案"
    if upload.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise BadFile(f"{label}超過 {settings.MAX_UPLOAD_MB} MB,請縮小後再上傳。")
    data = upload.read()
    ext = upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
    if data[:5] == b"%PDF-":
        if ext != "pdf":
            raise BadFile(f"{label}的副檔名與實際內容不符,請選擇原始檔案。")
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise BadFile("PDF 有密碼保護,請先移除密碼再上傳。")
            if not len(reader.pages):
                raise ValueError
        except BadFile:
            raise
        except Exception as e:
            raise BadFile("PDF 已損壞,無法開啟,請重新取得檔案。") from e
        return data, "application/pdf"
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "HEIF")) as im:
            fmt = im.format
            im.verify()
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "HEIF")) as im:
            im.load()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise BadFile(f"{label}不是可用的 PDF、JPG、PNG 或 HEIC,請重新選擇。") from e
    if fmt not in IMAGE_TYPES or ext not in IMAGE_TYPES[fmt][1]:
        raise BadFile(f"{label}的副檔名與實際內容不符,或不是可用的格式,請選擇原始檔案。")
    return data, IMAGE_TYPES[fmt][0]


def _find_page(img):
    """找出紙張四角並拉正;找不到明確的紙張時保留原圖。"""
    h, w = img.shape[:2]
    scale = 800 / max(h, w)
    small = cv2.resize(img, None, fx=scale, fy=scale) if scale < 1 else img
    scale = min(scale, 1)
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_RGB2GRAY), (5, 5), 0)
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return img
    c = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(c) / (small.shape[0] * small.shape[1])
    quad = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
    if len(quad) != 4 or not 0.3 < area < 0.97 or not cv2.isContourConvex(quad):
        return img
    p = quad.reshape(4, 2).astype(np.float32) / scale
    s, d = p.sum(1), p[:, 0] - p[:, 1]
    tl, br, tr, bl = p[s.argmin()], p[s.argmax()], p[d.argmax()], p[d.argmin()]
    W = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    H = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
    m = cv2.getPerspectiveTransform(np.float32([tl, tr, br, bl]), np.float32([[0, 0], [W, 0], [W, H], [0, H]]))
    return cv2.warpPerspective(img, m, (W, H))


def process_photo(data):
    """回傳 (處理後影像, 是否模糊)。"""
    with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "HEIF")) as raw:
        im = ImageOps.exif_transpose(raw).convert("RGB")
    if max(im.size) > 4000:
        im.thumbnail((4000, 4000))
    im = Image.fromarray(_find_page(np.asarray(im)))
    small = im.copy()
    small.thumbnail((2000, 2000))  # 判斷方向不需要原尺寸,可省時間
    turn = get_ocr().rotation(small)
    if turn:
        im = im.rotate(-turn, expand=True)
    g = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2GRAY)
    k = 1200 / max(g.shape)
    if k < 1:
        g = cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    return im, bool(cv2.Laplacian(g, cv2.CV_64F).var() < 60)


def to_pdf(images):
    out = io.BytesIO()
    images[0].save(out, "PDF", save_all=True, append_images=images[1:], resolution=200, quality=90)
    return out.getvalue()


def pdf_text(data):
    try:
        return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages[:3])
    except Exception:
        return ""


def clean(value):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value or "")).strip()


def clean_id(value):
    return clean(value).replace(" ", "").upper()


def extract_identity(text):
    """從文字中找出病患基本資料和日期。找不到就留空,不猜測。"""
    # 中文字之間的空白多半是辨識造成的
    t = re.sub(r"(?<=[\u4e00-\u9fff])[ \t]+(?=[\u4e00-\u9fff::])", "", unicodedata.normalize("NFKC", text or ""))

    def grab(pattern):
        m = re.search(pattern, t)
        return m.group(1).strip() if m else ""

    out = {
        "name": grab(r"姓名[ \t]*[::]?[ \t]*([\u4e00-\u9fff·・]{2,20})"),
        "mrn": grab(r"病[歷历]號碼?[ \t]*[::]?[ \t]*([A-Za-z0-9-]{3,30})").upper(),
        "national_id": grab(r"身[分份][證証](?:統一編號|字號|號碼)?[ \t]*[::]?[ \t]*([A-Za-z0-9]{6,20})").upper(),
        "date": "",
    }
    out["name"] = re.split(r"(?:性別|病歷|身分|身份|年齡|生日|出生)", out["name"])[0]
    m = re.search(r"(?:報告|檢驗|審核)日期[ \t]*[::]?[ \t]*(\d{2,4})[-/.年 ]+(\d{1,2})[-/.月 ]+(\d{1,2})", t)
    if m:
        y, mo, d = map(int, m.groups())
        try:
            out["date"] = date(y + 1911 if y < 1000 else y, mo, d).isoformat()
        except ValueError:
            pass
    return out
