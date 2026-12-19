"""N11 评测：把国标谓词表与本地词表对照，量化"本体漂移"。

本地词表**不手写**：从夹具本体声明、夹具实际原子、编译层产出三处自动汇总。
否则这个对照就成了"我列一份清单对比我列的另一份清单"。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bench import gate_runner, schema, seeds, variants  # noqa: E402
from tfm.compile import compile_text  # noqa: E402
from tfm.ingest import audit, citation_ok, conflict_candidates, load_terms, to_claim  # noqa: E402
from tfm.ingest.alignment import (check_arity_against_terms, check_coverage,  # noqa: E402
                                  check_evidence, load_ledger, summary)
from tfm.semantics import profile  # noqa: E402
from tfm.tsrl import compile_source, parse  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TERMS = HERE / "standards" / "its0293_1_rail.jsonl"
OUT = ROOT / "outputs"


def local_vocabulary() -> dict[str, int]:
    """本地实际使用的谓词 → 最大元数。三处来源缺一不可。"""
    vocab: dict[str, int] = {}

    def bump(name: str, arity: int) -> None:
        vocab[name] = max(vocab.get(name, 0), arity)

    # 1) 夹具本体里声明的
    for src in ("SRC_KNOWN", "SRC_SPEED", "SRC_COMPLIANT", "SRC_PERMIT"):
        res = compile_source(getattr(gate_runner, src))
        for sig in res.ontology.signatures():
            if sig.source != "builtin":
                bump(sig.name, len(sig.params))

    # 2) 夹具里真正出现的原子（含查询目标）
    cases: dict[str, dict] = {}
    for seed in seeds.SEEDS:
        cases[seed["input_record"]["sample_id"]] = seed["case"]
        for var in variants.build_variants(seed):
            cases[var["input_record"]["sample_id"]] = var["case"]
    inputs = schema.load_inputs(HERE / "samples" / "input.jsonl")
    for s in inputs:
        if s.task not in ("b3_bitemporal", "b4_unknown"):
            continue
        try:
            fx = gate_runner.build_fixture(s.family_id, cases[s.sample_id], s.input)
        except KeyError:
            continue
        for text in [spec["text"] for spec in fx.facts] + [fx.query]:
            atom = parse(f"fact {text};")[0].atom
            bump(atom.name, len(atom.args))

    # 3) 编译层产出的原子（`Compiled.facts` 是文本，需重新解析成原子）
    for s in inputs:
        for fs in compile_text(s.input).facts:
            try:
                atom = parse(f"fact {fs};")[0].atom
            except Exception:  # 该模板产出的文本不是合法事实，跳过但不掩盖
                continue
            bump(atom.name, len(atom.args))
    return vocab


def build_report() -> str:
    terms = load_terms(TERMS)
    local = local_vocabulary()
    a = audit(terms, local)
    cands = conflict_candidates(terms)
    claims = [to_claim(t) for t in terms]
    p = profile(claims)
    ok = sum(1 for t in terms if citation_ok(t, ROOT / "docs" / "_sources"))
    uniq = len({t.pred for t in terms})
    # N23：对齐台账（逐条证据、口径、自检）
    ledger = load_ledger()
    s = summary(ledger)
    evidence_problems = check_evidence(ledger)
    arity_problems = check_arity_against_terms(ledger, terms)
    coverage_problems = check_coverage(ledger, local)

    L = ["# N11 外部标准接入：国标谓词表 vs 本地词表", "",
         "数据来源：`docs/_sources/T_ITS 0293.1-2025 …通用定义.txt`（真实文件，53 条抽取，"
         "每条带 `文件:行号`）。本地词表由夹具本体、夹具原子、编译层产出三处自动汇总，无人为列单。",
         "", "## 1 抽取与回溯", "",
         f"- 抽出条款 **{len(terms)}** 条，去重谓词 **{uniq}** 个。",
         f"- 回溯校验：`文件:行号` 处确实出现该谓词名 **{ok}/{len(terms)}**。",
         f"- 同名重复定义：{a.duplicates or '无'}",
         f"- 全部 `Claim` 状态：{p['by_status']}（来源权威、状态已定，无需推断）", ""]

    L += ["## 2 本地词表对照", "",
          f"本地谓词 {len(local)} 个：{'、'.join(sorted(local))}", "",
          "| 类别 | 条数 | 明细 |", "|---|---|---|",
          f"| 已对齐（同名同元数） | {len(a.covered)} | "
          f"{'、'.join(n for n, _, _ in a.covered) or '无'} |",
          f"| 同名不同元数 | {len(a.arity_mismatch)} | "
          f"{'、'.join(f'{n}(标准{x}/本地{y})' for n, x, y in a.arity_mismatch) or '无'} |",
          f"| 本地自造（标准无此谓词） | {len(a.local_only)} | {'、'.join(a.local_only) or '无'} |",
          f"| 标准有、本地未实现 | {len(a.standard_only)} | 见 §3 |", ""]

    total = len(local)
    drift = len(a.local_only) / total if total else 0.0
    L += [f"**本体漂移率 {drift:.2%}**（{len(a.local_only)}/{total}）。"
          "这个数字是「我的夹具与国标没关系」的直接度量——不是缺陷，但它决定了论文里"
          "不能写「基于国标的谓词体系」这类表述。"
          "演进：N23 82.35%（14/17）→ N24 改名 `IsSection`→`IsTrackSegment` 后 76.47%（13/17）"
          "→ N25 合并重名 `Speed`→`HasTrainSpeed` 后 75.00%（12/16）"
          "→ N26 拆开限速主体后 76.47%（13/17）。三次改动均**零行为变化**"
          "（冻结哈希与 G2 三配置不变，见 §2.5 末）。N26 的「回升」不是进步，见 §2.5 口径必读。", ""]

    L += ["## 3 标准有、本地没有（借力的空间）", "",
          "| 谓词 | 元数 | 条款 | 定义 |", "|---|---|---|---|"]
    by_pred = {}
    for t in terms:
        by_pred.setdefault(t.pred, t)
    for name in a.standard_only:
        t = by_pred[name]
        L.append(f"| `{t.pred}` | {t.arity} | {t.clause or '-'} | {t.desc[:34]} |")
    L += ["", f"其中 **{len(a.appendix_only)} 个只在附录 B.2 出现、正文 §6 未定义**："
          f"{'、'.join(a.appendix_only) or '无'}。"
          "这属于标准自身的结构性缺口，任何声称「实现国标」的系统都得自行补定义。", ""]

    L += ["## 4 冲突候选（机器检出，必须人裁决）", "",
          "| 类型 | 谓词 | 行号 | 说明 |", "|---|---|---|---|"]
    for c in cands:
        L.append(f"| {c['kind']} | {' / '.join(c['names'])} | "
                 f"{','.join(str(x) for x in c['lines'])} | {c['note']} |")
    L += ["", "人工阅读另发现 2 处机器规则未覆盖、但同样需要裁决的：", "",
          "1. `IsTrack`（§6.3 i，轨道）与 `IsTrackSegment`（附录 B.2 b，轨道区段）——"
          "是否同一粒度，决定容量约束的计数对象。",
          "2. 控制中心三名并存：`IsOperationControlCentre`（§6.1 e）、"
          "`IsRailTrafficControlCenter`（§6.4 a）、`IsControlCenter`（附录 B.2 d）——"
          "拼写与修饰语都不同，若合并需给出映射表。", ""]

    L += ["## 4.5 顺带查出的本地内部不一致（历史与现状）", "",
          "**已修（D-21，N12）**：`Occupies` 曾是夹具本体二元 `Occupies(Train, Track)`、"
          "编译层产出三元 `Occupies(T1, Section_BC, 10)`，二元规则头匹配不上三元事实，"
          "规则**静默不触发**。现在拆成时点态 `Occupies/2` + 占用窗 `Occupancy/4`，"
          "`test_chain.py` 的静态对账与 `test_ingest.py` 的 `test_occupies_arity_is_unified` 双保险。",
          "",
          "**已修（D-33，N25）**：同一概念曾有 `Speed`（夹具/规则）与 `HasTrainSpeed`（编译层）"
          "两个名字——这与上面的 D-20 是同一类隐患（名字对不上，规则照样静默不触发）。"
          "现已全库统一为 `HasTrainSpeed`，并加 `test_no_legacy_speed_alias_left_in_code` 防退回。",
          "",
          "**已修（D-34，N26）**：还有一处**主体**层面的不一致——`Limit` 既被当成「区段限 120」"
          "（挂位置）又被当成「这趟车限 120」（挂列车）。编译器在题面只给列车、没给位置时产的是"
          "`Limit(T1, 120)`，而规则头按区段匹配 `Limit(tr, l)`，于是最典型的超速问句"
          "「T1 速度 132，限速 120，是否超速？」编译得出事实却**推不出任何结论**（答 UNKNOWN），"
          "而 B4-05 全绿是因为夹具自己造的就是区段级事实——从没走过「编译产物→规则」这条路。"
          "现拆为 `SectionSpeedLimit(位置, 值)` 与 `Limit(列车, 值)`，并补 `test_chain.py` 的"
          "三链测试（含「缺列车级事实只能答 UNKNOWN」这一语义后果的固化）。",
          "",
          "顺带更正 N23 台账一处**条款误标**：原把限速谓词的出处写成「6.3.3 / L442」，"
          "而 L442 的 `HasSpeedLimit` 属 §5.4 道路交通管控，轨道 §6（L469–595）根本没有"
          "位置级限速谓词。曾一度把轨道侧改名 `HasSpeedLimit` 去「对齐」，实为**跨域借名**，"
          "已撤回并改名 `SectionSpeedLimit`、判定 `absent`。",
          "",
          "教训一致：**「单点测试全绿」不等于「链路通」**。谓词名、元数、主体，任一处两侧不一致都会造成静默失效。", ""]

    L += ["## 2.5 对齐台账（N23 建表 / N24、N25、N26 各落一条）", "",
          f"台账条目 **{s['total']}** 条（与本地词表逐一对应，孤儿会被测试拦下）。", "",
          "| 判定 | 条数 | 含义 |", "|---|---|---|",
          f"| `same` | {s['counts']['same']} | 同名同元数 |",
          f"| `rename` | {s['counts']['rename']} | 标准有等价谓词，换个名字即可对齐 |",
          f"| `partial` | {s['counts']['partial']} | 标准有相关谓词，但主体/语义不完全一致 |",
          f"| `absent` | {s['counts']['absent']} | 标准确无对应，属本地自造 |", "",
          "| 口径 | 已对齐 | 漂移率 | 说明 |", "|---|---|---|---|",
          f"| 原始（同名才计） | {s['counts']['same']} | **{s['raw_drift']:.2%}** | "
          "N23 82.35%（14/17）→ N24 76.47%（13/17）→ N25 75.00%（12/16）"
          "→ N26 76.47%（13/17，回升≠进步） |",
          f"| 严格（same+rename） | {s['strict_aligned']} | {s['strict_drift']:.2%} | "
          "`rename` 已清零（N24 改名、N25 合并、N26 拆分），本口径与原始口径当前相同 |",
          f"| 宽松（+partial） | {s['loose_aligned']} | {s['loose_drift']:.2%} | 含语义近似，需先定主体 |", "",
          "台账逐条：", "",
          "| 本地谓词 | 元数 | 判定 | 标准谓词 | 条款/行 | 说明 |", "|---|---|---|---|---|---|"]
    for e in ledger:
        std = f"`{e.standard}`" if e.standard else "—"
        where = f"{e.clause} / L{e.line}" if e.line else "—"
        L.append(f"| `{e.local}` | {e.arity} | {e.verdict} | {std} | {where} | {e.note} |")
    L += ["", f"台账自检：证据行核对 {evidence_problems or '全部通过'}；"
              f"与标准元数核对 {arity_problems or '全部通过'}；"
              f"与本地词表覆盖核对 {coverage_problems or '全部通过'}。", "",
          "**口径必读**：仍带 `partial` 的一条（`Rain`）是「若改名」的**潜力值**，"
          "改起来要先统一主体，尚未落地；`IsTrackSegment`（N24）与 `HasTrainSpeed`（N25）是"
          "**已落地**的实测值。`SectionSpeedLimit` 与 `Limit` 两条都老实记 `absent`——"
          "轨道部分没有位置级限速谓词，这是**标准缺口**，不是本地偷懒。", "",
          "**一个反直觉的实测结果**：N25 合并重名后，原始口径从 76.47% 降到 75.00%，"
          "但**严格口径从 70.59% 升到 75.00%**（变差）。原因是那条重名在严格口径里本来算作"
          "「可无损改名」的红利（5/17），合并后红利率与分母一起消失（4/16）。"
          "这说明该指标同时受「重名」和「总数」影响，**不能当成唯一目标函数**——"
          "要不要合并应当看语义（一个概念只该有一个名字），而不是看这个数。", "",
          "**N24/N25/N26 为何不改结论**：N24 只动类名（`class Section` → `class TrackSegment`），"
          "N25 只把夹具/规则/测试里的 `Speed` 统一成编译器本来就产出的 `HasTrainSpeed`；"
          "N26 只把限速按主体拆成两个谓词、并把编译器漏抽的「限速 X」补上（该补只增加事实，"
          "不改既有结论）；"
          "实体常量、题面文本、冻结样本都一字未动，所以 `input_sha256`/`gold_sha256` 不变，"
          "G2 三配置（56.67% / 50.00% / 36.67%）逐位不变。能被这样安全改掉，"
          "正说明它们当初只是名字不同。N26 是唯一一处不只是改名：它还补了编译器漏抽的"
          "「限速 X」（只增加事实、不改既有结论），因此仍需逐条核对旧结论。", ""]

    L += ["## 5 与 `Claim` 的衔接", "",
          "53 条条款先入 `Claim(origin=\"ingest\", kind=\"signature\")`，"
          "证据字段是 `文件:行号`。**只有 §2 里「已对齐」的那部分允许合并进本地知识库**；"
          "自造谓词与冲突候选停在 `Claim` 层等待裁决，不静默改写既有知识。",
          "", "这与 N10 的 `conflict` 类对接：裁决为「矛盾」的候选会落进同一套统计。", ""]

    L += ["## 6 已知限制", "",
          "1. 只抽了「谓词定义」，没抽「规则条款」——标准里的约束（如容量、间隔）还没进来。",
          "2. 参数只有名字，没有类型与单位；`HasTrainCapacity` 的单位在标准中未写明。",
          "3. 只覆盖轨道交通部分；道路（§5）与水运（§7）未抽。",
          "4. 抽取用正则 + 跨行拼接启发式，遇到版式变化需重跑校验（`citation_ok` 会兜底）。",
          "5. 冲突候选只覆盖「同名/拼写/前缀」三类，语义级不一致仍需人工阅读。"]
    return "\n".join(L) + "\n"


def main() -> int:
    text = build_report()
    OUT.mkdir(exist_ok=True)
    (OUT / "n11_report.md").write_text(text, encoding="utf-8")
    terms = load_terms(TERMS)
    local = local_vocabulary()
    (OUT / "n11_detail.json").write_text(json.dumps(
        {"terms": [t.__dict__ | {"arity": t.arity} for t in terms],
         "local": local,
         "audit": audit(terms, local).to_dict(),
         "candidates": conflict_candidates(terms)}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print("\n".join(text.splitlines()[:14]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
