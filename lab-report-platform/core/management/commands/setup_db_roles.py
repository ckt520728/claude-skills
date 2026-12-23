import os

from django.core.management.base import BaseCommand
from django.db import connection

SQL = """
GRANT USAGE ON SCHEMA public TO lab_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO lab_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO lab_app;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON django_migrations FROM lab_app;
REVOKE UPDATE, DELETE, TRUNCATE ON core_auditlog FROM lab_app;
"""


class Command(BaseCommand):
    help = "設定網站使用的資料庫帳號權限:存取紀錄只能新增和讀取。"

    def handle(self, *args, **options):
        with connection.cursor() as c:
            c.execute("SELECT 1 FROM pg_roles WHERE rolname = 'lab_app'")
            if not c.fetchone() and os.environ.get("APP_DB_PASSWORD"):  # 雲端資料庫沒有初始化指令稿
                c.execute("CREATE ROLE lab_app LOGIN PASSWORD %s", [os.environ["APP_DB_PASSWORD"]])
            c.execute(SQL)
        self.stdout.write("資料庫權限已設定。")
