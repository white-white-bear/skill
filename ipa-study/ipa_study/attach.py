# -*- coding: utf-8 -*-
"""加注模式：给**已经定稿的文档**补一层逐词标注，不重排、不改写原文。

走 `ipa run` 那条线，产物是它自己的书；但现实里更常见的需求是：文稿已经校对、
翻译过，甚至已经排好版，只想在每个英文词上方加一行音标。这时候分章、断句、
写章节文案全是多余的，唯一要做的就是 align → annotate，然后把标注**交出去**。

输入两种，自动识别：

1. 词级 units（align 阶段的格式）
   [{"para": 0, "sents": [{"text": "...", "words": [
        {"surface": "This", "start": 4.08, "end": 4.46, "asr": "This",
         "lead": "", "punct": "."}]}]}]

2. 句级 lines（只有句子起止时间，最省事）
   [{"id": "p0", "text": "This hearing will come to order.", "start": 4.08, "end": 6.34}]

   第二种词内时间按音素数在句内摊分，标出的音高不是实测的 —— 这一点会写进
   报告的 `timing` 字段，用的人得知道。

输出：与输入同构的 units，每个词多出 ipa / accent / level / contour / weak / link。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import align as AL
from .tokenize import tokenize_punct


def _has_sents(items) -> bool:
    return bool(items) and isinstance(items[0], dict) and "sents" in items[0]


def load_timed(path):
    """读入并规范成 units 格式。返回 (units, kind, warnings)。"""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    items = raw.get("units") if isinstance(raw, dict) else raw
    if not isinstance(items, list) or not items:
        raise ValueError("文件里没有可用的条目：期望单位数组或 {\"units\": [...]}")

    if _has_sents(items):
        kind = "word"
        units = items
    elif "text" in items[0] and "start" in items[0]:
        kind = "sentence"
        units = _from_lines(items)
    else:
        raise ValueError("认不出格式：既不是 units（含 sents），也不是 lines（含 text/start）")

    warn = []
    if kind == "sentence":
        warn.append("句级输入：词内时间按音素数摊分，音高/重读不可当作实测证据")
    missing = sum(1 for p in units for s in p["sents"] for w in s["words"]
                  if w.get("asr") is None and w.get("timing") != "interpolated")
    if kind == "word" and missing:
        warn.append(f"{missing} 个词没有对应时间戳（asr 为空），已按邻居插值")
    return units, kind, warn


def _from_lines(lines) -> list:
    """句级 → 词级：句首句尾固定，中间按音素数摊。"""
    units = []
    for i, ln in enumerate(lines):
        toks = tokenize_punct(ln.get("text", ""))
        if not toks:
            continue
        t0 = float(ln.get("start", 0.0))
        t1 = float(ln.get("end", t0 + 0.25 * len(toks)))
        ws = [{"surface": w, "start": None, "end": None, "asr": None,
               "lead": lead, "punct": tail,
               "timing": "interpolated"} for lead, w, tail in toks]
        # 句内按音素数摊：不是每词塞固定 0.08 秒，否则测出来的时长和音高没意义
        t1 = max(t1, t0 + 0.05)
        weights = [AL._phone_weight(w["surface"]) for w in ws]
        tot = sum(weights) or 1
        cur = t0
        for w, wt in zip(ws, weights):
            span = (t1 - t0) * wt / tot
            w["start"], w["end"] = round(cur, 4), round(cur + span, 4)
            cur += span
        units.append({"para": ln.get("id", i), "sents": [
            {"idx": 0, "text": ln.get("text", ""), "words": ws}]})
    return units


def rebuild(sent) -> str:
    return "".join(w.get("lead", "") + w["surface"] + w.get("punct", "")
                   for w in sent["words"])


def verify_text(units) -> dict:
    """字符级回拼：把词按 lead+surface+punct 拼回去，和原句逐字比。

    这是"原文没被改动"唯一能拿出来的证据。排版器丢一个引号、吞一个连字符，
    在这里会立刻暴露。
    """
    bad, total = [], 0
    for p in units:
        for s in p["sents"]:
            if not s.get("text"):
                continue
            total += 1
            a = re.sub(r"\s+", "", s["text"])
            b = re.sub(r"\s+", "", rebuild(s))
            if a != b:
                bad.append({"para": p.get("para"), "text": s["text"], "rebuilt": rebuild(s)})
    return {"checked": total, "mismatched": len(bad), "samples": bad[:20]}


def stats(units) -> dict:
    from .annotate import timing_report
    ws = [w for p in units for s in p["sents"] for w in s["words"]]
    n = len(ws)
    hit = sum(1 for w in ws if w.get("asr"))
    acc = sum(1 for w in ws if w.get("accent"))
    tr = timing_report(units)
    return {"words": n,
            "aligned_ratio": round(hit / n, 4) if n else 0.0,
            "accent_ratio": round(acc / n, 4) if n else 0.0,
            "distributed_ratio": tr["distributed_ratio"]}


def run(audio_path, timed_path, out_path, window: float = 1800.0,
        work_dir=None, cfg=None, log=print) -> dict:
    """切 22k、建 Track（可窗口化）、标注、回拼校验、写结果。"""
    from . import audio as A
    from . import annotate as AN

    units, kind, warns = load_timed(timed_path)
    work = Path(work_dir or (Path(out_path).parent / "attach_audio"))
    work.mkdir(parents=True, exist_ok=True)
    w22 = work / "full_22k.wav"
    dur = A.probe_duration(audio_path)
    if not w22.exists():
        A.to_wav(audio_path, w22, rate=22050)
    log(f"音频 {dur:.1f}s · {len(units)} 段 · {kind} 输入")

    far = max((s["words"][-1]["end"] for p in units for s in p["sents"] if s.get("words")),
              default=0.0)
    if dur and far > dur + 5:
        warns.append(f"文本时间戳到 {far:.0f}s，超过音频长度 {dur:.0f}s —— "
                     f"可能不是同一份素材，标注会错位")
    bases = AN.annotate_windowed(units, w22, cfg, window,
                                 tmpdir=work / "win",
                                 on_window=lambda k, a, b, base:
                                 log(f"  窗口 {k} {a:7.1f}–{b:7.1f}s 基线 {base:.1f} Hz"))
    rep = {"words": stats(units), "text": verify_text(units),
           "kind": kind, "baseline_f0": [round(b, 1) for b in bases],
           "warnings": warns}
    if rep["words"]["aligned_ratio"] < 0.6:
        warns.append(f"词级命中率只有 {rep['words']['aligned_ratio']:.0%}，"
                     f"大量插值时间，重读判定不可信")
    if rep["text"]["mismatched"]:
        warns.append(f"{rep['text']['mismatched']} 句回拼与原文不一致：排版可能丢字")

    Path(out_path).write_text(json.dumps(units, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    rep_path = Path(out_path).with_suffix(".report.json")
    rep_path.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    return rep


def summarize(rep) -> str:
    w, t = rep["words"], rep["text"]
    lines = [f"词 {w['words']} · 词级命中 {w['aligned_ratio']:.1%} · "
             f"重读 {w['accent_ratio']:.1%} · 摊分配时 {w['distributed_ratio']:.1%}",
             f"回拼校验 {t['checked']} 句 · 不一致 {t['mismatched']} 句"]
    for x in rep["warnings"]:
        lines.append(f"  ! {x}")
    return "\n".join(lines)
