"""生成 outputs/corpus_kb_report.md（N118 语料知识库报告）。

用法：`$env:PYTHONPATH="src;."; python tools/report_corpus_kb.py`
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tfm.knowledge import corpus_kb  # noqa: E402

KB = ROOT / "data" / "kb"
OUT = ROOT / "outputs" / "corpus_kb_report.md"

DEMO_QUERIES = [
    "语义信息交互是什么",
    "前向链接与反向链接的区别",
    "交通语义知识库由什么组成",
    "隐性语义表示怎么理解",
    "自主式交通系统语法互操作",
    "交通状态可以用哪些属性表征",
]


def _j(name: str):
    return json.loads((KB / name).read_text(encoding="utf-8"))


def main() -> None:
    manifest = _j("manifest.json")
    counts = manifest["counts"]
    rj = json.loads((ROOT / "outputs" / "corpus_kb_report.json").read_text(encoding="utf-8"))
    mined = [json.loads(x) for x in (KB / "mined_candidates.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    terms = [json.loads(x) for x in (KB / "term_index.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    rels = [json.loads(x) for x in (KB / "term_relations.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    L = []
    a = L.append
    a("# TSRL 本地资料知识库构建报告（N118）")
    a("")
    a("## 1. 方法选型：保留 RAG 的 R，去掉 G")
    a("")
    a("你的原始要求是：**不要把豆包等大模型介入进来，不能有幻觉**。所以本知识库采用「检索增强抽取」而不是「检索增强生成」：")
    a("")
    a("| 技术 | 在通用 RAG 里的作用 | 本项目是否采用 | 原因 |")
    a("|---|---|---|---|")
    a("| 文档切块 + 章节路径 | 上下文单元 | 采用（沿用 1888 个 chunk，带 section 层级） | 每个片段可直接回溯到章节 |")
    a("| 向量嵌入（embedding） | 语义召回 | 暂不采用 | 需要额外神经网络模型与权重；当前环境无第三方库；且向量不可逐字核验 |")
    a("| 大模型生成答案 | 归纳成自然语言 | 不采用 | 会引入模型自己的措辞与幻觉，违背初衷 |")
    a("| BM25 / 倒排索引 | 关键词召回 | **采用（BM25F：正文 + 标题/章节）** | 纯统计、零依赖、可解释到词 |")
    a("| 领域词典分词（FMM） | 中文切词 | **采用** | 用 9 份资料抽出的词条与别名做词典，长词优先 |")
    a("| 统计新词发现（PMI+左右熵） | 发现未登录词 | **采用（输出候选，辅助切分）** | 无监督统计量，不生成词义 |")
    a("| TF-IDF 关键词 | 片段关键词 | **采用** | 权重可复算 |")
    a("| 共现图（同句 PMI） | GraphRAG 的图结构 | **采用（只建图，不让模型写摘要）** | 关系来自同句共现计数 |")
    a("| Rerank 重排模型 | 精排 | 暂不采用 | 同上，避免引入不可核验的神经模型 |")
    a("")
    a("一句话：**这是一个“可逐字核验”的知识库**——每个召回片段、每个关键词、每条词条定义都能追到 `chunk id → section → 原文子串`。")
    a("")
    a("## 2. 知识库的五层结构")
    a("")
    a("```text")
    a("L0 来源层   sources.json：9 份资料（标准 5 + 专著 1 + 硕士论文 2 + 科技报告 1），含 sha256")
    a("L1 片段层   chunks.jsonl：1888 个原文片段，带 source / section / chunk_id")
    a("L2 词典层   lexicon.jsonl：规范词 + 别名 + 类别 + 原文定义（无定义的留空）")
    a("L3 词条层   term_index.jsonl：规范词的定义、出处、频次、来源分布、同句共现词")
    a("L4 索引层   bm25_index.json（倒排 + 文档长度）、keyword_index.jsonl（每片段 top 关键词）")
    a("关系层       term_relations.jsonl：同句共现边（count、PMI）")
    a("```")
    a("")
    a("## 3. 构建统计")
    a("")
    a("| 指标 | 数值 |")
    a("|---|---|")
    a(f"| 原文片段 | {counts['chunks']} |")
    a(f"| 词典条目（规范词 + 别名） | {counts['lexicon']} |")
    a(f"| 统计新词候选 | {counts['mined']} |")
    a(f"| 可查规范词条 | {counts['terms_indexed']} |")
    a(f"| 倒排词项 | {counts['vocab_indexed']} |")
    a(f"| 同句共现关系边 | {counts['relations']} |")
    a("")
    a("## 4. 每份资料的 top 关键词（TF-IDF × 长度 × 章节命中 × 释义句式）")
    a("")
    for src, kws in rj["top_keywords_by_source"].items():
        a(f"- **{src}**：" + "、".join(f"{k}（{v}）" for k, v in kws[:10]))
    a("")
    a("## 5. 关键词组成示例（词条 = 规范词 + 原文定义 + 出处 + 分布 + 共现）")
    a("")
    for t in ("语义信息交互", "前向链接", "TSRL", "IsPedestrian", "SUMO"):
        e = corpus_kb.lookup(t)
        if not e:
            continue
        a(f"### {e['term']}")
        a(f"- 别名：{'、'.join(e['aliases']) or '（无）'}")
        a(f"- 定义（原文）：{e['def'] or '（原文未给定义）'}")
        a(f"- 定义出处：{e['def_ref'] or '—'}")
        if len(e.get("senses", [])) > 1:
            a("- 原文义项（多义并存，未合并）：" + "；".join(f"{s['def']}（{s['ref']}）" for s in e["senses"]))
        a(f"- 命中片段：{e['chunks']} 个；来源分布：{json.dumps(e['by_source'], ensure_ascii=False)}")
        if e["co_terms"]:
            a("- 同句共现：" + "、".join(f"{x[0]}（{x[1]} 次，PMI {x[2]}）" for x in e["co_terms"][:5]))
        a("")
    a("## 6. 统计新词候选（前 30，仅作切分辅助，不作定义）")
    a("")
    a("、".join(f"{m['term']}（{m['freq']}）" for m in mined[:30]))
    a("")
    a("## 7. 检索演示（BM25F，返回原文片段而非生成答案）")
    a("")
    for q in DEMO_QUERIES:
        info = corpus_kb.query_info(q)
        hits = corpus_kb.search(q, top_k=2)
        a(f"**问：{q}**")
        a("")
        a(f"- 切分/归一：{info['canonical']}")
        if not hits:
            a("- 无命中")
        for h in hits:
            snippet = h["text"].replace("\n", " ")[:150]
            a(f"- [{h['score']}] {h['chunk']}｜{h['short']}｜{h['section']}｜命中词：{'、'.join(h['matched'])}")
            a(f"  > {snippet}")
        a("")
    a("## 8. 如何复现与入库")
    a("")
    a("- 构建：`python tools/build_corpus_kb.py`（约 2–3 秒，纯标准库，无大模型、无联网）")
    a("- 查询：`python -m tfm.knowledge.corpus_kb \"语义信息交互是什么\"`")
    a("- 输出目录：`data/kb/`（manifest 记录输入/输出 sha256，可防篡改与复现）")
    a("- 接入现有问答：当前 `modes/material.py` 仍走旧的字符 n-gram 打分；`tfm.knowledge.corpus_kb` 是并行可用的新检索层，"
      "后续可在复核后替换或做 RRF 融合检索（融合只看名次，不生成文字）。")
    a("")
    a("## 9. 边界")
    a("")
    a("- 词条定义全部来自 `terms_corpus.jsonl` / `terms.jsonl` 的原文摘录，未新增任何模型措辞。")
    a("- 新词候选与共现边是统计结果，可能有泛词（如“进一步”），报告如实列出，`kinds=mined_candidate` 可一眼区分。")
    a("- BM25 只找「原文里出现过这些词」的片段，不会做同义改写；同义扩展依赖词典别名。")
    a("- 没有向量语义召回：换个完全不沾边的说法可能召回不到——这是为“可核验、无外部模型”付出的代价，已在检索演示中如实呈现。")
    a("")
    OUT.write_text("\n".join(L), encoding="utf-8")
    print("report ->", OUT)


if __name__ == "__main__":
    main()