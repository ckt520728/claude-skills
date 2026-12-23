import logging
import traceback


class SafeFormatter(logging.Formatter):
    """例外內容可能含身分證字號或姓名,紀錄檔只留例外類別和發生位置。"""

    def formatException(self, ei):
        return "".join(traceback.format_tb(ei[2])) + ei[0].__name__
