# -*- coding: utf-8 -*-
"""共用工具：讀場次、寫合法 JSON、選中文字型（cognitive-task-pilot）。"""
import json, math
from pathlib import Path

REGISTRY = Path(__file__).resolve().parent.parent / 'references' / 'hypotheses_registry.json'
CJK_FONTS = ['Microsoft JhengHei', 'PingFang TC', 'Heiti TC', 'Noto Sans CJK TC', 'Noto Sans TC', 'Noto Sans CJK JP',
             'Noto Sans CJK SC', 'Source Han Sans TC', 'WenQuanYi Zen Hei', 'Arial Unicode MS']


def load_registry(path=None):
    return json.loads(Path(path or REGISTRY).read_text(encoding='utf-8'))


def _read(f):
    text = f.read_text(encoding='utf-8-sig')
    if f.suffix == '.jsonl':
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get('sessions', [data])
    return data


def load_sessions(src):
    """讀 .json（陣列、單一場次或 {sessions: []}）、.jsonl 或整個資料夾；相同 session_id 只留一筆。"""
    p = Path(src)
    if p.is_file():
        files = [p]
    elif p.is_dir():
        files = [f for f in sorted(p.iterdir()) if f.suffix in ('.json', '.jsonl')]
    else:
        raise FileNotFoundError(f'Cannot load sessions from {src}')
    out, by_id = [], {}
    for f in files:
        for s in _read(f):
            if not (isinstance(s, dict) and s.get('task_id')):
                continue  # execution-audit.json 等非場次檔沒有 summary，下一行再擋一次
            if 'summary' not in s and 'trials' not in s:
                continue
            sid = s.get('session_id')
            if sid is None:
                out.append(s)
            elif sid not in by_id:
                by_id[sid] = len(out); out.append(s)
            else:
                out[by_id[sid]] = s
    return [s for s in out if isinstance(s.get('trials', []), list)]


def clean(v):
    """NaN／inf → None，避免寫出瀏覽器 JSON.parse 不接受的 NaN。"""
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    if hasattr(v, 'item'):
        v = v.item()
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v


def write_json(path, data):
    Path(path).write_text(json.dumps(clean(data), indent=2, ensure_ascii=False, allow_nan=False), encoding='utf-8')


def setup_font(plt):
    """回傳 L(zh, en)：找不到中文字型時改用英文標籤，而不是印出方框。"""
    import logging
    from matplotlib import font_manager
    logging.getLogger('matplotlib.font_manager').setLevel(logging.ERROR)
    names = {f.name for f in font_manager.fontManager.ttflist}
    font = next((f for f in CJK_FONTS if f in names), None)
    plt.rcParams.update({'font.family': font or 'DejaVu Sans', 'font.size': 10, 'axes.unicode_minus': False})
    return (lambda zh, en: zh) if font else (lambda zh, en: en)
