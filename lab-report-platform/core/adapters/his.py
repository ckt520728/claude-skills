"""HIS 匯出介面。send() 接收 ZIP 內容,回傳結果說明;失敗時拋出 HisError。"""
import csv
import hashlib
import io
import json
import os
import zipfile

from django.conf import settings
from django.utils import timezone


class HisError(Exception):
    pass


def read_package(data):
    """讀取並驗證匯出檔。HIS 廠商可參考這段確認格式。"""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            manifest = json.loads(z.read("manifest.json"))
            rows = list(csv.DictReader(io.StringIO(z.read("manifest.csv").decode("utf-8-sig"))))
            names = set(z.namelist())
            if len(rows) != len(manifest["reports"]):
                raise HisError("CSV 與 JSON 筆數不同")
            for r in manifest["reports"]:
                if r["pdf"] not in names or hashlib.sha256(z.read(r["pdf"])).hexdigest() != r["sha256"]:
                    raise HisError(f"{r['pdf']} 遺失或內容不符")
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        raise HisError("匯出檔格式錯誤") from e
    return manifest


class SimulatedReceiver:
    """模擬接收端:驗證內容,只留下不含個資的收件回條。"""

    def send(self, data):
        manifest = read_package(data)
        folder = settings.DATA_DIR / "his-simulated"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = timezone.now().strftime("%Y%m%dT%H%M%S%f")
        (folder / f"{stamp}.json").write_text(json.dumps({
            "received_at": timezone.now().isoformat(), "sha256": hashlib.sha256(data).hexdigest(),
            "reports": [{"order": r["order_code"], "pdf": r["pdf"]} for r in manifest["reports"]]}))
        return f"模擬接收端已驗證 {len(manifest['reports'])} 份"


class FolderAdapter:
    """把 ZIP 放進指定資料夾,供 HIS 端讀取。資料夾含完整個資,須由院方控管。"""

    def send(self, data):
        folder = settings.DATA_DIR / "his-outbox"
        folder.mkdir(parents=True, exist_ok=True)
        name = timezone.now().strftime("%Y%m%dT%H%M%S%f") + ".zip"
        tmp = folder / (name + ".part")
        tmp.write_bytes(data)
        os.chmod(tmp, 0o600)
        tmp.rename(folder / name)
        return f"已放入交換資料夾({name})"
