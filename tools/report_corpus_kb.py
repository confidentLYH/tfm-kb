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
    a("# TSRL 本地资料知识库构建报告（N118 + N119 向量嵌入）")
    a("")
    a("## 1. 方法选型：保留 RAG 的 R，去掉 G")
    a("")
    a("你的原始要求是：**不要把豆包等大模型介入进来，不能有幻觉**。所以本知识库采用「检索增强抽取」而不是「检索增强生成」：")
    a("")
    a("| 技术 | 在通用 RAG 里的作用 | 本项目是否采用 | 原因 |")
    a("|---|---|---|---|")
    a("| 文档切块 + 章节路径 | 上下文单元 | 采用（沿用 1888 个 chunk，带 section 层级） | 每个片段可直接回溯到章节 |")
    a("| 向量嵌入（本地分布向量） | 语义召回 | **N119 采用（PPMI 共现 + 随机投影 128 维）** | 来自语料自身共现统计，零外部权重、可复现 |")
    a("| 神经嵌入模型（bge / 豆包 embedding 等） | 语义召回 | 暂不采用，接口预留 | 需要外部模型权重；只要不生成，可按第 8 节接入替换召回层 |")
    a("| 大模型生成答案 | 归纳成自然语言 | 不采用 | 会引入模型自己的措辞与幻觉，违背初衷 |")
    a("| BM25 / 倒排索引 | 关键词召回 | **采用（BM25F：正文 + 标题/章节）** | 纯统计、零依赖、可解释到词 |")
    a("| 领域词典分词（FMM） | 中文切词 | **采用** | 用 9 份资料抽出的词条与别名做词典，长词优先 |")
    a("| 统计新词发现（PMI+左右熵） | 发现未登录词 | **采用（输出候选，辅助切分）** | 无监督统计量，不生成词义 |")
    a("| TF-IDF 关键词 | 片段关键词 | **采用** | 权重可复算 |")
    a("| 共现图（同句 PMI） | GraphRAG 的图结构 | **采用（只建图，不让模型写摘要）** | 关系来自同句共现计数 |")
    a("| 混合检索 RRF | 多路召回融合 | **N119 采用** | 只融合名次，不需要精排模型 |")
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
    a("向量层       embeddings.json（N119：域内词向量 + 1888 个片段向量，128 维）")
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
    a(f"| 向量词表 / 维度 / 文档向量 | {counts.get('embed_terms', 0)} / {counts.get('embed_dim', 0)} / {counts.get('embed_docs', 0)} |")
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
    a("## 8. 向量嵌入与混合检索（N119）")
    a("")
    a("### 8.1 本地分布向量怎么来的（零神经网络权重）")
    a("")
    a("1. **词表**：只取域内词条（N117 词条 + 人工术语 + 新词候选，去掉纯章节标题、语料频次 <3 的词后 "
      f"{counts.get('embed_terms', 0)} 个）——避免未登录双字碎片混进向量空间。")
    a("2. **共现**：每个原文片段按句切分，句内窗口 ±6 个词，统计词对共现次数 `cnt(w,c)`。")
    a("3. **PPMI**：`pmi = log2( cnt(w,c) * T / (row(w) * row(c)) )`，只保留正值，每词取前 60 个上下文。")
    a("4. **随机投影**：每个上下文词 c 生成确定性的 128 维 ±1 向量 `r(c)`（sha256 种子，可复现）；"
      "词向量 `v(w) = 归一化( Σ pmi(w,c) · r(c) )`。")
    embj = _j("embeddings.json")
    n_vec = sum(1 for v in embj["doc_vecs"] if any(v))
    a("5. **片段向量**：取片段内 TF-IDF 最高的 25 个词，加权平均后归一化；问句向量同样由词向量加权平均得到。"
      f"1888 个片段中有 {n_vec} 个得到非零向量，其余是纯公式/表格/符号片段（没有域内词），属预期。")
    a("6. **相似度**：余弦 `cos(q,d) = q·d`（两边都已单位化）；这来自 Harris 分布假设——经常在相同语境出现的词，向量更接近。")
    a("")
    a("> 这是「经典分布语义嵌入」（PPMI + 随机投影 ≈ 一个廉价的 LSA），不是神经网络，不需要下载任何模型权重；"
      "128 维、全部由语料共现统计决定，重跑逐字节一致。")
    a("")
    a("### 8.2 词向量近邻（统计相近词，不代表同义定义）")
    a("")
    for t in ("前向链接", "隐性语义表示", "交通语义知识库", "TSRL"):
        nb = corpus_kb.neighbors(t, top_k=5)
        a(f"- **{t}** → " + "、".join(f"{x['term']}（{x['score']}）" for x in nb))
    a("")
    a("### 8.3 三路检索演示：BM25F / 向量 / RRF 混合")
    a("")
    for q in ("语义信息交互是什么", "前向链接和反向链接", "交通语义知识库由什么组成"):
        a(f"**问：{q}**")
        a("")
        bm = corpus_kb.search(q, top_k=2)
        ve = corpus_kb.search_vector(q, top_k=2)
        hy = corpus_kb.search_hybrid(q, top_k=3)
        a("- BM25F：" + ("；".join(f"{h['chunk']}（{h['score']}）" for h in bm) or "无命中"))
        a("- 向量：" + ("；".join(f"{h['chunk']}（{h['score']}）" for h in ve) or "无命中"))
        a("- 混合 RRF：" + ("；".join(f"{h['chunk']}（rrf {h['rrf']}）" for h in hy) or "无命中"))
        a("")
    a("### 8.4 向量检索的真实边界")
    a("")
    a("- 问句里**至少有一个词落在域内词表**，向量才有值；比如“两个推理方向反过来找证据”切出来的词都不在词表，"
      "向量返回空、由 BM25 或词条查询兜底——这是零外部权重必须接受的代价，报告不粉饰。")
    a("- 向量只负责“召回候选片段”，不生成答案；最终展示的仍是 `chunk id + 原文子串`，可逐字复核。")
    a("- 向量空间基于共现，会把“前向链接/反向链接/推理机制”放得很近，但不会替你下定义。")
    a("")
    a("### 8.5 如果要换成真正的神经嵌入模型（如 bge-small-zh，接口已预留）")
    a("")
    a("1. 在本机虚拟环境安装推理依赖与**本地权重**（例如 `onnxruntime + tokenizers` 或 `sentence-transformers`），"
      "把 `bge-small-zh-v1.5` 放到项目内 `models/`，全程不调用任何在线 API。")
    a("2. 写一个 20 行的适配器，把片段文本映射成向量：`embed_docs(texts) -> list[list[float]]`，输出归一化向量即可（只编码，不生成文字）。")
    a("3. 按 `embeddings.json` 的同一结构另存 `embeddings_neural.json`（`doc_ids` + `doc_vecs` + `dim`），"
      "或在 `corpus_kb._emb()` 增加 `method` 开关。")
    a("4. `search_hybrid` 不需要改：它只吃两路有序列表做 RRF；把向量路换成神经向量即可，BM25F 作为精确词召回保底。")
    a("5. 必须守住的底线：**检索到的原文片段才能进答案；不得把片段喂给生成模型改写**；每个命中仍要报 `chunk/section/score`。")
    a("")

    a("## 9. 如何复现与入库")
    a("")
    a("- 构建：`python tools/build_corpus_kb.py`（约 5 秒，纯标准库，无大模型、无联网）")
    a("- 查询：`python -m tfm.knowledge.corpus_kb \"语义信息交互是什么\"`；向量与混合见 `tfm.knowledge.corpus_kb.search_vector / search_hybrid / neighbors`")
    a("- 输出目录：`data/kb/`（manifest 记录输入/输出 sha256，可复现、可防篡改）")
    a("- 接入现有问答：当前 `modes/material.py` 仍走旧的字符 n-gram 打分；`tfm.knowledge.corpus_kb` 是并行可用的新检索层，"
      "后续可在复核后替换，或保留旧检索做三路 RRF（只看名次，不生成文字）。")
    a("")
    a("## 10. 边界")
    a("")
    a("- 词条定义全部来自 `terms_corpus.jsonl` / `terms.jsonl` 的原文摘录，未新增任何模型措辞。")
    a("- 新词候选与共现边是统计结果，可能有泛词（如“进一步”），报告如实列出，`kinds=mined_candidate` 可一眼区分。")
    a("- BM25 只找「原文里出现过这些词」的片段；向量只覆盖域内词；两者都找不到时宁可返回空，不编。")
    a("- 没有接入神经嵌入模型：本机未安装相关依赖、也没有模型权重；上表里所有“向量”结果均来自本地分布向量（128 维 PPMI+随机投影）。")
    a("")
    OUT.write_text("\n".join(L), encoding="utf-8")
    print("report ->", OUT)


if __name__ == "__main__":
    main()