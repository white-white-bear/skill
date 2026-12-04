# -*- coding: utf-8 -*-
"""加注模式与行间注单元的测试。不需要音频。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ipa_study import attach as AT          # noqa: E402
from ipa_study import annotate as AN        # noqa: E402
from ipa_study.cli import pick_pdf          # noqa: E402


def _line(text, t0, t1, i=0):
    return {"id": i, "text": text, "start": t0, "end": t1}


# ---------------------------------------------------------------- 句级 → 词级

def test_lines_split_keeps_text_and_span():
    units = AT._from_lines([_line("This hearing will come to order.", 4.0, 6.4)])
    ws = units[0]["sents"][0]["words"]
    assert [w["surface"] for w in ws] == ["This", "hearing", "will", "come", "to", "order"]
    assert ws[0]["start"] == 4.0
    assert abs(ws[-1]["end"] - 6.4) < 1e-6
    # 中间词时间必须单调且落在句内
    for a, b in zip(ws, ws[1:]):
        assert a["start"] <= a["end"] <= b["start"] + 1e-9
        assert 4.0 <= a["start"] <= 6.4
    # 摊分出来的词不做重读判定
    for w in ws:
        assert w["asr"] is None and w["timing"] == "interpolated"


def test_rebuild_is_char_identical():
    text = 'He said, "hello" to Wozniak — didn’t stop.'
    units = AT._from_lines([_line(text, 0.0, 3.0)])
    assert AT.rebuild(units[0]["sents"][0]).replace(" ", "") == text.replace(" ", "")


# ---------------------------------------------------------------- 回拼校验

def test_verify_text_detects_lost_punct():
    units = AT._from_lines([_line("We are in a global race.", 0.0, 2.0)])
    assert AT.verify_text(units)["mismatched"] == 0
    units[0]["sents"][0]["words"][-1]["punct"] = ""      # 模拟排版吞掉句号
    assert AT.verify_text(units)["mismatched"] == 1


def test_verify_text_ignores_whitespace():
    units = AT._from_lines([_line("a  b   c.", 0.0, 1.0)])
    units[0]["sents"][0]["words"][0]["punct"] = "  "     # 词间多空格不算改动
    assert AT.verify_text(units)["mismatched"] == 0


# ---------------------------------------------------------------- 分窗

def _units(n_sents, per_sent=4, gap=1.0, sent_len=2.0):
    units, t = [], 0.0
    for i in range(n_sents):
        ws = []
        for k in range(per_sent):
            ws.append({"surface": f"w{i}_{k}", "start": t, "end": t + sent_len / per_sent,
                       "asr": "x", "lead": "", "punct": "." if k == per_sent - 1 else ""})
            t += sent_len / per_sent
        units.append({"para": i, "sents": [{"idx": 0, "text": " ".join(w["surface"] for w in ws),
                                           "words": ws}]})
        t += gap
    return units


def test_windows_never_split_a_sentence():
    units = _units(20)
    wins = AN.windows(units, 10.0)
    assert len(wins) > 1
    seen = set()
    for a, b, sents in wins:
        for s in sents:
            for w in s["words"]:
                assert a - 1e-6 <= w["start"] and w["end"] <= b + 1e-6
            seen.add(id(s))
    assert len(seen) == 20          # 每句都恰好落在一个窗口里


def test_windows_cover_everything_once():
    units = _units(15)
    cov = [s for _, _, ss in AN.windows(units, 12.0) for s in ss]
    assert len(cov) == len({id(s) for s in cov}) == 15


# ---------------------------------------------------------------- qa 选文件

def test_pick_pdf_prefers_newest(tmp_path=None):
    import tempfile
    import time
    with tempfile.TemporaryDirectory() as d:
        a = Path(d) / "sample.pdf"
        b = Path(d) / "book.pdf"
        a.write_bytes(b"%PDF-1")
        time.sleep(0.01)
        b.write_bytes(b"%PDF-2")
        assert pick_pdf(d).name == "book.pdf"
        assert pick_pdf(d, a).name == "sample.pdf"


# ---------------------------------------------------------------- WordRow

def test_wordrow_lays_out_and_measures():
    try:
        from ipa_study.render import WordRow
        from ipa_study.render.theme import Theme
        from reportlab.pdfgen import canvas
        th = Theme.from_config({})
    except Exception as e:                       # 缺字体时跳过，不算失败
        print(f"skip: {e}")
        return
    words = [{"surface": "This", "ipa": "ˈðɪs", "accent": True, "level": "M",
              "contour": "→", "lead": "", "punct": ""},
             {"surface": "hearing", "ipa": "ˈhɪərɪŋ", "accent": False, "level": "M",
              "contour": "→", "weak": {"vowel": "ə"}, "link": "resyllable"},
             {"surface": "is", "ipa": "ɪz", "accent": False, "level": "L",
              "contour": "→", "lead": "", "punct": "."}]
    row = WordRow(words, width=400, theme=th)
    w, h = row.wrap(400, 10000)
    assert h > 0 and len(row.lines) >= 1
    c = canvas.Canvas("NUL" if sys.platform == "win32" else "/dev/null")
    row.drawOn(c, 0, 100)
    c.save()


def main():
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  ok   {name}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL {name}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} 通过")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
