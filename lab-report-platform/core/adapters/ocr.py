"""文字辨識。輸入單頁影像,輸出純文字。全部在本機執行。"""


class TesseractEngine:
    def text(self, image):
        import pytesseract

        try:
            return pytesseract.image_to_string(image, lang="chi_tra+eng", config="--psm 6", timeout=40)
        except (RuntimeError, pytesseract.TesseractError):
            return ""

    def rotation(self, image):
        import pytesseract

        try:
            osd = pytesseract.image_to_osd(image, output_type=pytesseract.Output.DICT, timeout=15)
        except (RuntimeError, pytesseract.TesseractError):
            return 0
        return osd["rotate"] if osd.get("orientation_conf", 0) >= 2 else 0


class NullEngine:
    """不辨識,全部由人員手動填寫。"""

    def text(self, image):
        return ""

    def rotation(self, image):
        return 0


class FixedEngine(NullEngine):
    """測試用,回傳固定文字。"""

    result = "姓名:測試病患一\n病歷號:T000101\n身分證字號:TEST000001\n報告日期:2026-12-23"

    def text(self, image):
        return self.result
