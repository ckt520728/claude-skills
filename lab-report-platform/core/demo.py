"""虛構報告的產生器,只供展示與測試。"""
import io

from PIL import Image, ImageDraw, ImageFont

LABS = ["代檢甲醫院", "代檢丙檢驗中心", "代檢乙檢驗所"]
ITEMS = {"血鉀": 0, "血中肌酸酐": 0, "血液培養": 5, "甲狀腺刺激素": 2, "維生素 B12": 3}
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"


def fake_page(order, items, **wrong):
    im = Image.new("RGB", (1240, 1754), "white")
    d = ImageDraw.Draw(im)

    def put(x, y, s, size=38, fill="black"):
        d.text((x, y), s, font=ImageFont.truetype(FONT, size, index=3), fill=fill)

    put(120, 700, "虛構報告 僅供測試", 110, "#eeeeee")
    put(120, 100, f"{order.lab.name} 檢驗報告", 56)
    lines = [f"姓名:{wrong.get('name', order.name)}", f"病歷號:{wrong.get('mrn', order.mrn)}",
             f"身分證字號:{wrong.get('national_id', order.national_id) or '無'}", f"報告日期:{order.order_date}"]
    if order.birth_date:
        lines.append(f"出生日期:{order.birth_date}")
    for i, s in enumerate([*lines, "", *[f"{getattr(x, 'name', x)}    (虛構數值)" for x in items]]):
        put(120, 240 + i * 75, s)
    return im


def fake_pdf(order, items, **wrong):
    out = io.BytesIO()
    fake_page(order, items, **wrong).save(out, "PDF", resolution=150)
    return out.getvalue()
