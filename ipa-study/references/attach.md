# 加注：给已经定稿的文档补音标

`ipa run` 那条线的产物是**它自己的书**：分章、断句、写章节文案、排版。
但更常见的需求是反过来的——文稿已经校对、翻译、甚至已经排好版，
只想在每个英文词上方加一行音标，**原文一个字都不能动**。

这种活儿走 `ipa attach`。它只做 align → annotate，不碰你的排版。

## 一条命令

```bash
ipa attach --audio 听证会.m4a --timed 实录.json --out ann.json
```

- `--timed`：时间化的文本，两种格式都认（自动识别）
- `--out`：标注结果，与输入同构，每个词多出 `ipa / accent / level / contour / weak / link`
- 同时在旁边写一个 `ann.report.json`：命中率、回拼校验、基线、警告
- `--window 900`：长素材分窗测音，默认整段

## 输入的两种格式

**词级（最好，音高是实测的）**——`align` 阶段的 units 直接就能喂：

```json
[{"para": 0, "sents": [{"text": "This hearing will come to order.", "words": [
   {"surface": "This", "start": 4.08, "end": 4.46, "asr": "This", "lead": "", "punct": ""}
]}]}]
```

**句级（省事，但音高是推的）**——只有句子起止时间：

```json
[{"id": "l0", "text": "This hearing will come to order.", "start": 4.08, "end": 6.34}]
```

句级输入时，词内时间按音素数在句内摊分，所有词标 `timing: "interpolated"`，
音标、弱读、连读、失爆、吞音、浊化照常（这些是规则判定），**音高与重读
不当作实测证据**。报告里会明说，别把这种产物当"测出来的"卖。

## 退出码

| 码 | 含义 |
|---|---|
| 0 | 成功 |
| 2 | 输入不认识 / 文件不存在 |
| 15 | **回拼不一致**：你的排版器丢字了，先修它 |

## 加注模式的三条验收线

普通流程的 `qa` 是"比例健不健康"，加注模式要看的是另一套：

| 指标 | 阈值 | 不达标说明什么 |
|---|---|---|
| 词级命中率 | ≥ 85% 才出全书；< 60% 直接停 | 文本和音频不是同一份，或 ASR 漏词太多；大量插值时间会让重读成片失效 |
| 字符级回拼一致 | 必须 100% | 排版吞了引号、连字符、破折号；或者分词把 `co-founding` 拆坏了 |
| 摊分配时比例 | ≤ 35% | 声学对齐和文本错位，音高读数不可信 |

回拼校验是把每个词按 `lead + surface + punct` 拼回去，和原句逐字符比（忽略空白）。
这是"原文没被改动"唯一能拿出来的证据——**没有它，别说自己没改原文**。

## 一行没标上就整行退回

如果某一行拿不到标注（对齐失败、格式不认识），**整行退回原文排法**，
不要只标一半。半标的行看起来像"这一段没有重读"，读者分不出来。

排版侧的做法是：`ann.get(key)` 为空就画普通段落，不要画半空的行间注。

## 在自己的文档里用

`render.WordRow` 是一个不依赖本书骨架的 reportlab Flowable，
塞进任何 platypus 文档：

```python
from ipa_study.render import WordRow
from ipa_study.render.theme import Theme

th = Theme.from_config({})            # 自动解析 IPA 字体与中文衬底字体
for sent in para["sents"]:
    row = WordRow(sent["words"], width=width, theme=th,
                  en_size=9.6, ipa_size=6.5, lead=31)
    story.append(row)
```

它会自己做换行、词列对齐、宽音标压字号、连读弧、音高箭头。
中文译文、说话人标签、时间码仍由你自己的排版器负责——
这正是"加注"和"重排版"的分界。

## 还没有的

`ipa retime`：拿音频 + 已有句级时间的文本，回采词级时间。现在只能整段重跑
`ipa asr`（CPU 上约 0.76× 实时，三小时素材要两个多小时）。下一步做**按句开窗**
的强制对齐，能快一个数量级，但要引入 torch/wav2vec2，等有人真的需要再上。
