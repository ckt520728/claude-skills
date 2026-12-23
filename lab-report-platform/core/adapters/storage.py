import os
import re
import uuid

from django.conf import settings


class LocalStorage:
    """檔案存在主機資料夾,檔名是亂數,不含任何病患資料。"""

    def __init__(self):
        self.root = settings.DATA_DIR / "reports"

    def _path(self, key):
        if not re.fullmatch(r"[0-9a-f]{2}/[0-9a-f]{32}", key):
            raise ValueError("bad key")
        return self.root / key

    def save(self, data):
        name = uuid.uuid4().hex
        key = f"{name[:2]}/{name}"
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(path, 0o400)
        return key

    def read(self, key):
        return self._path(key).read_bytes()

    def delete(self, key):
        self._path(key).unlink(missing_ok=True)


class MemoryStorage:
    """測試用。"""

    data = {}

    def save(self, data):
        name = uuid.uuid4().hex
        key = f"{name[:2]}/{name}"
        self.data[key] = data
        return key

    def read(self, key):
        return self.data[key]

    def delete(self, key):
        self.data.pop(key, None)
