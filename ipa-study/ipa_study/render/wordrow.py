# -*- coding: utf-8 -*-
"""可复用的行间注单元。

`Renderer` 那一套是为"整本书"写的：页面骨架、页眉、分节全绑在一起，想把它
塞进别人已经排好版的文档里用不了。这个 Flowable 只做一件事：把一串词按列
摆好，音标压在词上方，重读标等级与走向，弱读标元音变化，连读画弧。

放进任何 reportlab platypus 文档：

    from ipa_study.render import WordRow
    story.append(WordRow(words, width=460, theme=th))

words 的每个元素：
    surface / lead / punct        —— 词形与前后标点
    ipa                           —— 音标（必填）
    accent / level / contour      —— 重读、H/M/L、走向
    weak                          —— {"vowel": "ə"} 之类，可缺
    link                          —— 连读类型，可缺
"""
from __future__ import annotations

from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Flowable


def _w(t, f, s):
    try:
        return stringWidth(t, f, s)
    except Exception:
        return len(t) * s * 0.5


class WordRow(Flowable):
    def __init__(self, words, width, theme, en_size: float = 10.0,
                 ipa_size: float = 8.0, mark_size: float = 6.6,
                 tiny_size: float = 5.6, lead: float = 34.0,
                 pad: float = 5.6, space_after: float = 4.0):
        Flowable.__init__(self)
        self.words = words
        self.aw = width
        self.th = theme
        self.en_size = en_size
        self.ipa_size = ipa_size
        self.mark_size = mark_size
        self.tiny_size = tiny_size
        self.lead = lead
        self.pad = pad
        self.sa = space_after
        self.lines = []
        self.off_ipa = ipa_size + 2.2
        self.off_mark = self.off_ipa + mark_size + 2.4
        self.off_weak = -(tiny_size + 1.2)

    # ---------------------------------------------------------------- 排
    def _cells(self):
        out = []
        for w in self.words:
            en = w.get("lead", "") + w["surface"] + w.get("punct", "")
            ipa = w.get("ipa") or ""
            ew = _w(en, self.th.ipa_font, self.en_size)
            size = self.ipa_size
            iw = _w(ipa, self.th.ipa_font, self.ipa_size)
            # 音标比词宽太多时压字号，否则一个数字词会把整行撑开
            if iw > max(ew * 1.7, 34):
                size = max(5.6, self.ipa_size * max(ew * 1.7, 34) / iw)
                iw = _w(ipa, self.th.ipa_font, size)
            out.append(dict(w=w, en=en, ipa=ipa, size=size,
                            cw=max(ew, iw) + self.pad))
        return out

    def wrap(self, aw, ah):
        W = (aw if aw > 0 else self.aw) - 1
        cells = self._cells()
        lines, cur, used = [], [], 0.0
        for c in cells:
            if cur and used + c["cw"] > W:
                lines.append(cur)
                cur, used = [], 0.0
            cur.append(c)
            used += c["cw"]
        if cur:
            lines.append(cur)
        self.lines = lines
        self.height = self.lead * len(lines) + self.sa
        return aw, self.height

    def draw(self):
        c = self.canv
        for i, line in enumerate(self.lines):
            base = self.height - self.sa - self.lead * (i + 1) + self.en_size * 0.92
            self._draw(c, line, base)

    # ---------------------------------------------------------------- 画
    def _draw(self, c, line, base):
        x = 0.0
        prev = None
        prev_right = 0.0
        for cell in line:
            cx = x + cell["cw"] / 2
            en_left = cx - _w(cell["en"], self.th.ipa_font, self.en_size) / 2
            w = cell["w"]
            if prev is not None and w.get("link") and en_left - prev_right > 1.8:
                self._tie(c, prev_right, en_left, base - 2.6)
            c.setFillColor(self.th.ink)
            c.setFont(self.th.ipa_font, self.en_size)
            c.drawCentredString(cx, base, cell["en"])

            col = (self.th.accent if w.get("accent")
                   else (self.th.weak if w.get("weak") else self.th.ipa))
            c.setFillColor(col)
            c.setFont(self.th.ipa_font, cell["size"])
            c.drawCentredString(cx, base + self.off_ipa, cell["ipa"])

            if w.get("accent"):
                c.setFillColor(self.th.accent)
                c.setFont(self.th.ipa_font, self.mark_size)
                c.drawCentredString(cx - 2.4, base + self.off_mark,
                                    w.get("level", "M"))
                self._arrow(c, cx + 3.4, base + self.off_mark + 1.7,
                            w.get("contour", "→"))
            if w.get("weak") and w["weak"].get("vowel"):
                c.setFillColor(self.th.weak)
                c.setFont(self.th.ipa_font, self.tiny_size)
                c.drawCentredString(cx, base + self.off_weak, w["weak"]["vowel"])

            prev = w
            prev_right = cx + _w(cell["en"], self.th.ipa_font, self.en_size) / 2
            x += cell["cw"]

    def _tie(self, c, x1, x2, y):
        c.setStrokeColor(self.th.link)
        c.setLineWidth(0.7)
        if x2 - x1 < 3:
            return
        mid = (x1 + x2) / 2
        p = c.beginPath()
        p.moveTo(x1 - 1.0, y + 2.0)
        p.curveTo(mid, y - 2.6, mid, y - 2.6, x2 + 1.0, y + 2.0)
        c.drawPath(p, stroke=1, fill=0)

    def _arrow(self, c, x, y, contour):
        """走向用矢量画，不依赖字体里有没有箭头字形。"""
        c.setStrokeColor(self.th.accent)
        c.setLineWidth(0.7)
        h = 2.0
        if contour == "↗":
            c.line(x - 2.4, y - h, x + 2.4, y + h)
            c.line(x + 2.4, y + h, x + 2.4, y + h - 2.2)
            c.line(x + 2.4, y + h, x + 2.4 - 2.2, y + h)
        elif contour == "↘":
            c.line(x - 2.4, y + h, x + 2.4, y - h)
            c.line(x + 2.4, y - h, x + 2.4, y - h + 2.2)
            c.line(x + 2.4, y - h, x + 2.4 - 2.2, y - h)
        else:
            c.line(x - 2.4, y, x + 2.4, y)
            c.line(x + 2.4, y, x + 2.4 - 1.8, y + 1.4)
            c.line(x + 2.4, y, x + 2.4 - 1.8, y - 1.4)
