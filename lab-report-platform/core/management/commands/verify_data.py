import hashlib
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from core.adapters import get_storage
from core.documents import sha256
from core.models import ReportFile


class Command(BaseCommand):
    help = "列出每張資料表的筆數與內容摘要,並檢查每個報告檔案都存在且未變更。備份前後比對用。"

    def handle(self, **options):
        out = {}
        with connection.cursor() as c:
            c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY 1")
            for (t,) in c.fetchall():
                c.execute(f'SELECT x::text FROM "{t}" x ORDER BY 1')
                rows = [r[0] for r in c.fetchall()]
                out[t] = [len(rows), hashlib.sha256("\n".join(rows).encode()).hexdigest()[:16]]
        bad = 0
        for f in ReportFile.objects.all():
            try:
                bad += sha256(get_storage().read(f.key)) != f.sha256
            except OSError:
                bad += 1
        out["報告檔案"] = [ReportFile.objects.count(), f"異常 {bad}"]
        self.stdout.write(json.dumps(out, ensure_ascii=False, indent=1))
        if bad:
            raise CommandError(f"有 {bad} 個檔案遺失或內容不符。")
