# -*- coding: utf-8 -*-
"""公開前的去識別化檢查。只讀取，不修改任何檔案，也不連網。

用法: python check_deid.py <資料夾> [--terms 禁用詞.txt]
禁用詞檔每行一個詞(院名、單位、專案代號、網址等),# 開頭為註解;請放在要公開的資料夾外。
結束代碼: 0 沒有發現;1 有發現;2 用法錯誤。
"""
import argparse
import html
import pathlib
import re
import sys
import zipfile

SKIP = {".git", "node_modules", "__pycache__", ".venv"}
OFFICE = {".docx", ".xlsx", ".pptx"}
MANUAL = {".pdf", ".png", ".jpg", ".jpeg", ".heic", ".gif", ".webp", ".zip", ".tgz", ".gz", ".doc", ".xls",
          ".sqlite3", ".db", ".dump"}
SECRET_FILES = re.compile(r"^(\.env(\..+)?|.*\.(pem|key|p12|pfx)|credentials.*\.json)$", re.I)
PATTERNS = [
    ("私密金鑰", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("API 金鑰", re.compile(r"\b(AIza[\w-]{35}|gh[pousr]_\w{36,}|github_pat_\w{40,}|sk-ant-[\w-]{20,}|AKIA[A-Z0-9]{16})")),
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*[a-z]{2,}", re.I)),
    ("本機路徑", re.compile(r"[A-Z]:[\\/]+Users[\\/]+\w+|/(?:home|Users)/\w+|我的雲端(?=硬碟)", re.I)),
    ("雲端網址", re.compile(r"[\w-]+(?:\.[\w-]+)*\.(?:run\.app|web\.app|firebaseapp\.com|vercel\.app|ts\.net)\b", re.I)),
]
ID = re.compile(r"(?<![A-Za-z0-9])([A-Z])([1289A-D])(\d{8})(?![A-Za-z0-9])", re.I)
EXAMPLE = {"A123456789"}  # 通用範例號碼,不回報
LETTER = dict(zip("ABCDEFGHJKLMNPQRSTUVXYWZIO", range(10, 36)))


def valid_id(m):
    """身分證字號或居留證號的檢查碼是否正確。"""
    first = LETTER[m[1].upper()]
    second = m[2] if m[2].isdigit() else str(LETTER[m[2].upper()] % 10)
    digits = [first // 10, first % 10] + [int(c) for c in second + m[3]]
    return sum(d * w for d, w in zip(digits, (1, 9, 8, 7, 6, 5, 4, 3, 2, 1, 1))) % 10 == 0


def read(path):
    """回傳 (文字, 是否需人工檢查)。"""
    if path.suffix.lower() in OFFICE:
        try:
            with zipfile.ZipFile(path) as z:
                parts, pictures = [], False
                for n in z.namelist():
                    if n.endswith((".xml", ".rels")):
                        raw = z.read(n).decode("utf-8", "replace")
                        raw = re.sub(r"</(?:w:p|a:p|si|c|row)>", "\n", raw)
                        parts.append(html.unescape(re.sub(r"<[^>]+>", "", raw)))
                    pictures = pictures or "/media/" in n
                return "\n".join(parts), pictures
        except zipfile.BadZipFile:
            return "", True
    if path.suffix.lower() in MANUAL:
        return "", True
    data = path.read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace"), False
    if b"\0" in data[:4096]:
        return "", True
    try:
        return data.decode("utf-8-sig"), False
    except UnicodeDecodeError:
        return data.decode("cp950", "replace"), False


def scan(root, terms):
    found, manual = [], []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if not path.is_file() or SKIP & set(rel.parts):
            continue
        name = rel.as_posix()
        found += [(name, 0, "檔名含禁用詞", t) for t in terms if t.lower() in name.lower()]
        if SECRET_FILES.match(path.name) and not path.name.endswith((".example", ".sample")):
            found.append((name, 0, "可能的密碼或金鑰檔", path.name))
        text, by_eye = read(path)
        if by_eye:
            manual.append(name)
        for no, line in enumerate(text.splitlines(), 1):
            low = line.lower()
            found += [(name, no, "禁用詞", t) for t in terms if t.lower() in low]
            for label, rx in PATTERNS:
                found += [(name, no, label, m[0][:12] + "…") for m in rx.finditer(line)]
            found += [(name, no, "檢查碼正確的證號", m[0][:2] + "********") for m in ID.finditer(line)
                      if valid_id(m) and m[0].upper() not in EXAMPLE]
    return found, manual


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="公開前的去識別化檢查")
    ap.add_argument("folder", type=pathlib.Path)
    ap.add_argument("--terms", type=pathlib.Path)
    a = ap.parse_args()
    if not a.folder.is_dir():
        ap.error("找不到資料夾")
    terms = []
    if a.terms:
        lines = a.terms.read_text(encoding="utf-8-sig").splitlines()
        terms = [t.strip() for t in lines if t.strip() and not t.startswith("#")]
    else:
        print("注意:沒有提供 --terms,不會檢查院名和單位名稱。")
    found, manual = scan(a.folder, terms)
    for name, no, label, what in found:
        print(f"[{label}] {name}{':' + str(no) if no else ''}  {what}")
    if manual:
        print(f"\n需要人眼檢查的檔案({len(manual)}):")
        print("\n".join("  " + n for n in manual))
    print(f"\n發現 {len(found)} 項。" + ("" if found else "這不代表完全沒有個資,仍須人工檢查。"))
    print("本工具不檢查 git 歷史,請用不含原歷史的副本公開。")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
