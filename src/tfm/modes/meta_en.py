"""N95（D-110）：英文的元信息 / 能力自述 / 转交三类出口。

三类都不是交通判定，而是「这个系统自己」的说明。英文版与中文版同源：
- 规模数字一律调用 `modes.meta` / `modes.capability` 的现场计数函数，不写死；
- 转交族的结构（缺什么 / 从哪来 / 为什么不做 / 我能答的那一小块）与中文版同构，
  只把措辞换成英文，不新增承诺；
- 带数字或 `[` 的英文句子不进元信息/能力/转交（与中文同一条护栏）。
"""

from __future__ import annotations

import re

from ..llm import contract
from . import capability, judge_rules, meta, terms
from .terms_en import load as load_en

_NUM = re.compile(r"\d|\[")


def _low(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


# ============================================================ 能力自述（英文）
_CAPABILITY_CUES = (
    "what can you do", "what can you answer", "what can i ask", "what do you do",
    "who are you", "what are you", "what is this system",
    "how do i use you", "how to use you", "how can i use you", "how do you work",
    "how does this system work", "how does it work", "are you reliable", "is this system reliable",
    "your capabilities", "what are your capabilities", "what are your functions",
    "what functions do you have", "what are you capable of", "what is your purpose",
    "what do you support", "what questions can you answer", "what can i ask you",
    "show me what you can do", "help me get started", "how do i get started", "getting started",
    "what are your limits", "what can't you do", "what can not you do",
    "introduce yourself", "tell me about yourself",
    "what can this system do", "what does this system do", "what does it do",
)


def looks_capability_en(text: str) -> bool:
    t = _low(text).strip(" ?!.。！？")
    if not t or _NUM.search(t):
        return False
    if t in ("help", "what is this", "what's this", "what is it", "what's that"):
        return True
    return any(c in t for c in _CAPABILITY_CUES)


def render_capability_en() -> str:
    n_cases, n_fam, fams = capability._judge_families()
    n_terms, n_std = capability._terms()
    fam_txt = f" ({n_fam} families: {', '.join(fams)})" if fams else ""
    lines = [
        "I answer three kinds of questions, each with a different level of reliability—"
        "how to ask and why you can trust it are written together below.",
        "",
        "1) Judgement (strongest; Grade A evidence: clause + source line)",
        "   I judge: over capacity, minimum headway satisfied, speeding, topology reachability.",
        "   Example: \"BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?\"",
        f"   Basis: local clause bank + predicate alignment; measured on {n_cases} benchmark questions"
        f"{fam_txt}, with six metrics reported separately, not merged into one score.",
        "",
        "2) Computation (Grade B: recomputable) — travel time, average speed, trains per hour from headway, "
        "capacity vs demand, speed-unit conversion, interval overlap, unit-check, sums, small MILP ordering.",
        "   Examples: \"120 km at 80 km/h, how long does it take?\"; "
        "\"capacity 1800 veh/h, demand 1950 veh/h, by how much is demand exceeded?\"",
        "   Every answer carries inputs, formula and independent re-checks; if re-checking fails, no number is returned.",
        "",
        f"3) Definitions (Grade A verbatim / Grade P project definition) — {n_terms} terms, "
        f"of which {n_std} are standard clause texts.",
        "   Examples: \"What is capacity?\", \"What is an occupancy window?\", "
        "\"What is the difference between capacity and train capacity?\"",
        "   If a term is not in the glossary, I say so and show what the glossary contains; I do not invent a definition.",
        "",
        "What I do not do (please do not expect these from me—I return a handoff sheet saying what is missing, "
        "where such data usually comes from, and the small part I can answer):",
        "   · Prediction: will a train be delayed, will tomorrow be congested—needs historical data and a model.",
        "   · Optimisation: how to plan a whole timetable—I only enumerate orderings on a tiny single-track example.",
        "   · Real-time: how many trains are on the line now—I have no live data feed.",
        "   · Open-ended chat and subjective evaluation—I only do checkable judgements.",
        "   (A handoff is not a capability rating: it only says I do not do that class of question.)",
        "",
        "Language: Chinese and English are both accepted. English answers come from the same deterministic "
        "pipeline (translation is limited to the registered English question patterns; unsupported English "
        "patterns receive an explicit boundary reply, never a guessed answer).",
        "Common boundary: every conclusion carries a grade and a source; \"not judged\" is not \"passed\"; "
        "100% is benchmark performance, not generalisation.",
    ]
    return "\n".join(lines)


# ============================================================ 元信息（英文）
def _pred_in(text: str) -> str | None:
    return meta._pred_in(text)


def _answer_clause_en(pred: str) -> str:
    std = [r for r in meta._standards() if str(r.get("pred")) == pred]
    if std:
        r = std[0]
        return (
            f"`{pred}` comes from {r.get('source')} clause {r.get('clause')}, "
            f"source-file line {r.get('line')}:\n"
            f"    {r.get('text')}\n"
            f"Gloss: {r.get('desc')}; arity {r.get('arity')}, arguments: {', '.join(r.get('args') or [])}.\n"
            "Check the line directly under `bench/standards/`; no need to trust me."
        )
    led = [e for e in meta._alignment() if str(e.get("local")) == pred]
    if not led:
        return (f"`{pred}` is not found in the clause bank or the alignment ledger—either spelled differently "
                "or it is not a predicate of this system. Only registered names are recognised; unknown ones "
                "are treated as undefined, not guessed.")
    e = led[0]
    verdict = {
        "absent": "no corresponding predicate in the standard (absent); defined by this system",
        "rename": "the standard has an equivalent predicate, renamed (rename)",
        "partial": "the standard has a related predicate, but subject or semantics differ (partial)",
        "same": "same name and arity as the standard (same)",
    }.get(str(e.get("verdict")), str(e.get("verdict")))
    body = f"`{pred}` (arity {e.get('arity')}) has no clause number in the standard—{verdict}.\n"
    if e.get("standard"):
        body += f"    Corresponding standard predicate: `{e.get('standard')}`, clause {e.get('clause')}"
        body += f", source-file line {e.get('line')}.\n" if e.get("line") else ".\n"
    if e.get("evidence"):
        body += f"    Ledger evidence (original): {e.get('evidence')}\n"
    if e.get("note"):
        body += f"    Why it was created (original Chinese note): {e.get('note')}\n"
    body += ("    Source: `bench/standards/alignment.json`, this entry under `entries`; the ledger requires "
             "a source line for every row, so the fact that it is project-defined is itself checkable.")
    return body


def _license_en() -> str:
    from pathlib import Path  # noqa: PLC0415

    root = Path(__file__).resolve().parents[3]
    found = sorted(p.name for p in root.glob("LICENSE*")) + sorted(p.name for p in root.glob("COPYING*"))
    if found:
        return (f"The repository root contains `{found[0]}`; the terms in that file govern "
                f"(files seen now: {', '.join(found)}).")
    return (
        "No `LICENSE` / `COPYING` file was found at the repository root—so strictly speaking this repository "
        "currently declares no open-source license.\n"
        "    It is publicly visible on GitHub (confidentLYH/tfm-kb), but 'publicly visible' is not "
        "'permission to reuse'. To reuse code or content, ask the repository owner for permission first, "
        "or follow a LICENSE file once one is added.\n"
        "    Commercial use is therefore not granted by default; compliance risk is a legal judgement and "
        "this system does not provide legal advice."
    )


def _api_en() -> str:
    return (
        "Three entry points, none requiring network access:\n"
        "    1) CLI one question: `python -m tools.ask \"BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?\"`\n"
        "    2) JSONL batch (optional `session` for multi-turn): `python -m tfm.serve --in req.jsonl`; "
        "one request per line, one response per line, bad input returns an error code instead of an exception.\n"
        "       Request: `{\"id\":\"q1\",\"question\":\"...\",\"session\":\"s1\",\"facts\":[\"Capacity(Section_BC, 2)\"]}`; "
        "response uses the same 15 contract fields, strict JSON (no free-form prose outside the fields).\n"
        "    3) Local HTTP endpoint (used by the web page): `python -m tfm.serve.http --port 8765`; "
        "`GET /api/health` for liveness, `POST /api/ask` with JSON {question, session?, facts?}; `GET /` serves the page. "
        "Binds only to 127.0.0.1, not open to the public internet.\n"
        "    There is no image/chart export endpoint, and the API does not accept file uploads."
    )


def _security_en() -> str:
    return (
        "Stated honestly, based on the current code and deployment:\n"
        "    · The local endpoint binds 127.0.0.1:8765 only and has no authentication—local use only; "
        "do not expose it directly to the public internet or forward the port.\n"
        "    · Judgements and computations run locally: no external model or API is called, and your questions/files "
        "are not uploaded by the code. If the page is hosted on GitHub Pages, however, the page itself is a public static file.\n"
        "    · No telemetry and no auto-update: updating code or data means pulling the repository and restarting the service yourself.\n"
        "    · It stores no account names or passwords and reads no other browser/desktop data; sessions live only in the "
        "current server process memory and are cleared on restart.\n"
        "    It is not a security-certified product and cannot promise 'absolutely secure' or compliance endorsement; "
        "for production, add authentication, HTTPS and permission isolation yourself."
    )


def _citation_en() -> str:
    n = len(meta._standards())
    return (
        "This system gives a minimal checkable citation style only; it does not provide journal or "
        "GB/T 7714 formatting:\n"
        "    1. Standard clause (Grade A): T/ITS 0293.1—2025, *Autonomous Traffic System — Traffic "
        "Semantic Representation Language — Part 1: General Definitions*, clause 6.1; attach the source "
        "line when checking the original (e.g. docs/_sources/T_ITS 0293.1-2025 ...txt).\n"
        "    2. Project operational definition (Grade P): label it \"project operational definition "
        "(this system, not a standard clause)\"; do not cite it as a standard clause.\n"
        f"    3. This local bank currently extracts {n} railway-part clauses from T/ITS 0293.1; check the "
        "original before citing, and do not fill citations for parts not included."
    )


def _usage_en() -> str:
    return (
        "Three ways to use it; pick one:\n"
        "    1) Web Q&A (most intuitive): start the local server `python -m tfm.serve.http --port 8765` "
        "(or double-click `web_ask.cmd`), open `http://127.0.0.1:8765/` in a browser, and type in the '问一句' tab; "
        "the '使用指南' tab lists all examples.\n"
        "    2) Command line: `python tools/ask.py \"BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?\"`, "
        "or `python -m tfm.serve --in req.jsonl --out resp.jsonl` for JSONL batch processing.\n"
        "    3) Integrate into your program: `POST http://127.0.0.1:8765/api/ask` with JSON {question, session?}; "
        "returns the 15 contract fields.\n"
        "    Suggested first step: ask 'What can you do?' and then adapt the examples in the usage guide; "
        "every conclusion, code and evidence item can be checked back."
    )


def _visual_en() -> str:
    return (
        "There is no image or chart generation endpoint or model: this system outputs text and strict JSON "
        "(15 fields + recomputable proof data).\n"
        "    The web page itself is a knowledge-base console (tables and plain text: overview / ask / terms / clauses / "
        "predicates & alignment / question bank / handoff / samples / cloud architecture / usage guide); it does not draw "
        "line charts or diagrams.\n"
        "    To plot results, take the JSON returned by `/api/ask` or `web/data/*.json` and use your own chart library—this "
        "system does not pretend to be an image-generation or visualisation model."
    )


def _formula_en(text: str) -> str:
    low = _low(text)
    if "average speed" in low:
        body = ("average speed = distance ÷ time (distance in km, time converted to hours; result in km/h). "
                "Example: \"120 km takes 2 hours, what is the average speed?\".")
    elif "travel" in low or "duration" in low:
        body = ("travel time = distance ÷ speed (unify units first: km with km/h; convert the hour result to minutes). "
                "Example: \"120 km at 80 km/h, how long does it take?\" → 1.5 hours = 90 min; the system attaches an "
                "independent recomputation card.")
    elif "per hour" in low or "trains" in low or "capacity" in low:
        body = ("trains per hour = floor(60 ÷ minimum headway in minutes); example: "
                "\"minimum headway 3 minutes, how many trains per hour?\".")
    else:
        body = ("every numeric question runs a deterministic formula with an independent re-check; see the computation "
                "list under 'What can you do?'.")
    return (
        "This is a registered deterministic formula, not a guess:\n    " + body + "\n"
        "    When the required unit-bearing values are missing, the system only asks for the missing quantity "
        "(it does not guess units); no formula is forced onto an unregistered question type."
    )


def _reliability_en(c: dict) -> str:
    return (
        "Separate 'can it be checked' from 'how much does it cover':\n"
        f"    · Checkable: conclusions come from local clauses/question bank plus deterministic checks or recomputation; "
        f"each answer carries a verdict, codes and evidence. The current {c['cases']}-question benchmark ({c['families']} "
        "families) regresses both answers and refusals, but these are measurements on this set, not a capability ceiling.\n"
        "    · Bounded: terms distinguish standard text (Grade A) from project operational definitions (Grade P); "
        "out-of-vocabulary phrasing is told plainly; no prediction, timetable optimisation, real-time status or small talk; "
        "no external model is called, so it does not produce fluent fabricated citations.\n"
        "    · Still can be wrong: out-of-vocabulary NLU, complex multi-turn or cross-type follow-ups, and unenumerated "
        "input edges; this system has no third-party certification and does not vouch for other systems. For important "
        "decisions, open the clause text / recomputation card and verify it yourself."
    )


def _origin_en() -> str:
    return (
        "This is a research/engineering prototype, not a trained general-purpose LLM:\n"
        "    · TSRL (Transport Semantic Representation Language) is the formal semantic interface; traffic clauses, terms, "
        "question bank and samples are four local plain-text tables. Judgements use deterministic rules/checkers, numeric "
        "questions use independent recomputation, and no external model is called.\n"
        "    · The iteration history and design decisions are in the repository: `docs/DEVELOPMENT_LOG.md` (rounds N0–N100), "
        "`docs/PROJECT_ARCHITECTURE.md`, `docs/MODULE_ROADMAP.md`; usage and entry points are in `README.md`.\n"
        "    · It covers only a checkable slice (capacity / minimum headway / speeding / topology reachability plus "
        "definitions, computation and meta information); everything else is handed off or refused honestly, not posed as "
        "a full-domain transport model."
    )


def _greeting_en(text: str) -> str:
    low = _low(text).strip(" ?!.。！？")
    if any(k in low for k in ("thank", "thanks", "thx")):
        head = "You're welcome."
    elif any(k in low for k in ("bye", "goodbye", "see you")):
        head = "Goodbye."
    else:
        head = "Hello."
    return (
        head + " I am a TSRL-based verifiable reasoning prototype for transport; I do not do open-ended chat or "
        "general-purpose Q&A.\n"
        "    You can ask: \"What is minimum headway?\", \"BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?\", "
        "\"120 km at 80 km/h, how long does it take?\", or \"What can you do?\" / \"How do I use this system?\"."
    )


_GREETING_RE = re.compile(r"^\s*(?:hi|hello|hey|thanks|thank\s+you|bye|goodbye|see\s+you)\b[\s!.。！？]*$", re.I)


def _standard_docs_en(c: dict) -> str:
    from pathlib import Path  # noqa: PLC0415

    root = Path(__file__).resolve().parents[3]
    src = root / "docs" / "_sources"
    files = sorted(p.name for p in src.glob("T_ITS 0293*.txt")) if src.is_dir() else []
    docs = "\n".join(f"    · `docs/_sources/{name}`" for name in files) or \
        "    (no T_ITS 0293 source text found under local `docs/_sources/`)"
    return (
        "The system relies on the locally stored T/ITS 0293 series source texts (not web paraphrases):\n" + docs + "\n"
        f"    The railway part has been extracted to clause JSONL `bench/standards/its0293_1_rail.jsonl`, "
        f"{c['clauses']} clauses; each row carries clause number, source-file line and original sentence. Ask e.g. "
        "\"Which clause defines Occupancy?\" for a single row.\n"
        "    Coverage and copyright of the source text follow the issuing standards body; this system only quotes and "
        "cross-checks locally and does not replace the original standard."
    )


def _schema_en() -> str:
    ver = contract.SCHEMA_VERSION
    fields = getattr(contract, "FIELDS", None)
    if fields:
        body = ", ".join(f"`{f}`" for f in fields)
    else:
        body = ("`schema_version` `question` `action` `verdict` `answer` `check` `codes` "
                "`clarify` `caveats` `route` `trace` `mode` `grade` `compute` `handoff`")
    return (
        f"Contract version `{ver}`. Top-level fields of one answer:\n    {body}\n"
        "The field set is a contract: adding fields bumps the version, removing fields is not allowed. "
        "`mode` says which outlet answered, `grade` is the evidence grade "
        "(A verbatim clause / P project self-description / B recomputable / D boundary only)."
    )


def _corpus_en(c: dict) -> str:
    return (
        "Four kinds of local files, all plain text directly readable in a text editor:\n"
        f"    · Standard clauses `bench/standards/*.jsonl` — {c['clauses']} rows, each with a clause number and source line\n"
        f"    · Term glossary `data/terms/terms.jsonl` (+ English sidecar `terms_en.jsonl`) — {c['terms']} terms "
        f"({c['terms_std']} standard texts + {c['terms'] - c['terms_std']} project definitions)\n"
        f"    · Verifiable question bank `bench/verifiable` — {c['cases']} questions / {c['families']} families, "
        "with gold answers and refusal annotations\n"
        "    · Frozen samples `bench/samples/` — inputs + gold labels for regression\n"
        "No web scraping, no training corpus, no external model calls: the knowledge is in these tables."
    )


def _scale_en(c: dict) -> str:
    return (
        f"Counted live from the files just now: clauses {c['clauses']}, terms {c['terms']}, "
        f"questions {c['cases']} ({c['families']} families), predicates {c['predicates']} (alignment ledger entries).\n"
        "These numbers are not memorised—they are counted from the files, so they change when the data changes."
    )


def _stat_caliber_en(c: dict) -> str:
    return (
        "'Statistical caliber' means the conventions under which a set of traffic-volume numbers is comparable. "
        "This system carries no provincial observation data, so it can only state what a caliber should specify—"
        "it will not report a number for any province:\n"
        "    · Observation object and spatial scope: which road segment / cross-section / toll gate; province-level or network-wide; duplicate sections included or not\n"
        "    · Time resolution and period: 5 min / 15 min / hour / day / peak hour; holidays included or not\n"
        "    · Counting rule: trips or trains; converted to passenger-car units (pcu) or not; by direction / vehicle type; how missing or abnormal values are handled\n"
        "    · Units: veh/h, pcu/h, trains/h, etc., and the conversion from raw units to reporting units\n"
        "    · Version and provenance: detector / statistical yearbook / platform export; caliber changes and revision history\n"
        "This system's own caliber: knowledge exists only in four kinds of local files (clauses / terms / question bank / "
        f"frozen samples); sizes are counted live (clauses {c['clauses']}, terms {c['terms']}, questions {c['cases']}); "
        "no network access, no table fabrication.\n"
        "For provincial traffic-volume observations: not provided—the system returns a data-request handoff sheet; "
        "to ask what data this system itself has, ask \"where does your data come from\"."
    )


def _alignment_en() -> str:
    led = meta._alignment()
    if not led:
        return "The alignment ledger `bench/standards/alignment.json` cannot be read; I cannot answer this one."
    tally: dict[str, int] = {}
    for e in led:
        tally[str(e.get("verdict"))] = tally.get(str(e.get("verdict")), 0) + 1
    en = {"same": "same name & arity", "rename": "renamed alignment",
          "partial": "partial alignment", "absent": "absent in standard (project-defined)"}
    parts = ", ".join(f"{en.get(k, k)} {v}" for k, v in sorted(tally.items(), key=lambda kv: -kv[1]))
    return (
        f"Checked predicate by predicate, not by resemblance: {len(led)} local predicates in use, {parts}.\n"
        "    Each ledger row has four things: local name / standard name (null if none) / clause number + source line / "
        "verdict + evidence.\n"
        "    Four verdicts only: same, rename, partial, absent (absent = not in the standard, project-defined; "
        "must state why it was created).\n"
        "    Absent predicates are not hidden: `bench/standards/alignment.json` is directly readable."
    )


def _overlap_rule_en() -> str:
    return (
        "Two cases, with different conclusions—the difference is whether it is the same train:\n"
        "    · Two windows of the same train overlap: judged `CONFLICT` (one train cannot occupy two places in a "
        "section at once; contradictory data), not a capacity shortage.\n"
        "    · Windows of two different trains overlap: normal capacity and headway checking.\n"
        "    · Touching endpoints are not overlap: occupancy windows are half-open; `T1 [0,8)` and `T2 [8,10)` "
        "touch at 8, which is not part of T1, so they do not overlap.\n"
        "To have it checked, write both windows, e.g. \"Do T1 [0,8) and T2 [8,10) overlap?\"."
    )


def _not_judged_en(word: str) -> str:
    return (
        f"I cannot conclude whether this counts as {word}—this system does not judge {word}.\n"
        "What it can judge is the upstream fact: whether occupancy exceeds capacity, whether headway is satisfied, "
        "whether numbers agree.\n"
        "If you need a congestion conclusion, you need flow / density / speed data first; that is traffic-flow "
        "evaluation and outside this system.\n"
        "To have the checkable part judged: \"BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?\"."
    )


def _deploy_en() -> str:
    return (
        "Private deployment is supported: pure Python standard library; `pyproject.toml` has `dependencies = []`; "
        "no external models or external APIs are called.\n"
        "    Data stays on the intranet: all checks run in local memory; networking is used only if you publish a web page yourself.\n"
        "    Works offline: runs with the network disconnected (`python -m tfm.serve` and desktop shortcuts read local files only).\n"
        "The only external requirement is Python 3.11+."
    )


_META_CUES = (
    "statistical caliber", "statistics caliber", "statistical convention", "statistical scope",
    "statistical definition", "statistics standard", "statistical standard", "statistical basis",
    "caliber of the statistics",
    "schema", "fields", "response format", "what does the api return",
    "output format", "json format", "response structure", "answer fields", "contract fields",
    "API", "http", "endpoint", "batch", "jsonl", "json", "how to call", "how can i call",
    "how do i call", "interface", "integrate", "call your api", "call the api",
    "how to use the api", "rest api", "local server", "web interface", "command line",
    "private deploy", "private deployment", "deploy privately", "on-prem", "on prem", "offline",
    "intranet", "self-hosted", "self hosted", "no internet", "without internet", "air-gapped",
    "data privacy", "keeps data local", "standalone", "dependencies",
    "requires internet", "require internet", "need internet", "network connection",
    "run locally", "local deployment", "use it privately", "private use",
    "deploy", "deployment",
    "license", "licence", "open source", "open-source", "copyright", "can i reuse",
    "permission to use", "commercial use",
    "where does your data come from", "where do your data come from", "where is your data from",
    "where is the data from", "data source", "data from", "your data", "what data do you have",
    "knowledge source", "where is your knowledge", "knowledge comes from",
    "corpus", "what standard", "based on what standard", "knowledge base",
    "how many clauses", "how many terms", "how many questions", "how many predicates",
    "how many cases", "how many samples", "how many rules", "how many items",
    "number of clauses", "number of terms", "number of questions", "number of rules",
    "size of the knowledge base", "knowledge base size", "how big is your knowledge base",
    "how large is the knowledge base", "what is in your knowledge base",
    "alignment", "predicate alignment", "aligned", "which predicates aligned",
    "alignment with the standard",
    "overlap rule", "when do two occupancy windows overlap", "when do occupancy windows overlap",
    "when do windows overlap", "do touching windows overlap", "does touching count as overlap",
    "do you judge congestion", "do you judge delay", "is congestion judged", "is delay judged",
    "count as congestion", "count as delay", "can you judge congestion", "can you judge delay",
    "do you evaluate congestion", "can you measure congestion",
    "does congestion count", "does delay count",
    # N101：与中文 N100 元信息出口对齐
    "is this system safe", "is this system secure", "is it safe to use", "is it secure",
    "are there security risks", "security risk", "data leak", "leak data", "leaks data",
    "leaks my data", "privacy", "telemetry", "auto-update", "auto update",
    "compliance risk", "commercial", "legal advice", "copyright",
    "how do i use", "how to use", "how can i use", "usage guide", "user guide",
    "usage instructions", "how do i start",
    "can you draw", "can you make a chart", "can you generate a chart", "generate a chart",
    "make a chart", "draw a chart", "plot a chart", "create a chart", "visualization",
    "can you output an image", "export an image", "generate an image", "image export",
    "formula", "how is travel time calculated", "how is average speed calculated",
    "how do you calculate", "calculation formula",
    "is your data reliable", "is this reliable", "how accurate", "accurate",
    "hallucinate", "hallucination", "any hallucinations",
    "who made this", "who built this", "who created this",
    "where did this system come from", "where does this system come from",
    "history of this system", "project background", "why was this system built",
    "standard text", "original text", "source document", "source file",
    "which standard", "what standard is this based on", "what standard is it based on",
    # N104：引用格式（与中文 N104 citation 出口对齐）
    "citation format", "how to cite", "how do i cite", "how to reference", "reference format",
    # N105：四类判定的规则说明（词表与文案独立在 judge_rules.py）
    *judge_rules.CUES_EN,
)


def looks_meta_en(text: str) -> bool:
    t = text or ""
    if not t.strip() or _NUM.search(t):
        return False
    low = _low(t)
    if _GREETING_RE.match(low):
        return True
    if _pred_in(t) and (any(k in low for k in ("clause", "defined", "definition", "source", "where"))
                        or re.match(r"^\s*(?:what\s+is|what's|define)\b", low)):
        return True
    return any(c.lower() in low for c in _META_CUES)


def answer_meta_en(text: str, Answer):
    t = (text or "").strip()
    if not looks_meta_en(t):
        return None
    low = _low(t)
    c = meta._counts()
    pred = _pred_in(t)
    if pred and (any(k in low for k in ("clause", "defined", "definition", "source", "where"))
                 or re.match(r"^\s*(?:what\s+is|what's|define)\b", low)):
        body, kind = _answer_clause_en(pred), "clause_of_pred"
    elif _GREETING_RE.match(low):
        body, kind = _greeting_en(t), "greeting"
    elif any(k in low for k in ("statistical caliber", "statistics caliber", "statistical convention",
                                "statistical scope", "statistical definition", "statistics standard",
                                "statistical standard", "statistical basis", "caliber of the statistics")):
        body, kind = _stat_caliber_en(c), "stat_caliber"
    elif ("overlap rule" in low or ("overlap" in low and any(
            k in low for k in ("when do", "touching", "count as")))):
        body, kind = _overlap_rule_en(), "overlap_rule"
    elif ("congestion" in low or "delay" in low) and any(
            k in low for k in ("judge", "count as", "count", "do you", "can you", "is it", "is congestion",
                               "is delay", "evaluate", "measure")):
        word = "congestion" if "congestion" in low else "delay"
        body, kind = _not_judged_en(word), "not_judged"
    elif any(k in low for k in ("is this system safe", "is this system secure", "is it safe to use",
                                "is it secure", "security risk", "are there security risks",
                                "data leak", "leak data", "leaks data", "leaks my data", "privacy",
                                "telemetry", "auto-update", "auto update")):
        body, kind = _security_en(), "security"
    elif any(k in low for k in ("license", "licence", "open source", "open-source", "copyright",
                                "can i reuse", "permission to use", "commercial", "compliance risk",
                                "legal advice")):
        body, kind = _license_en(), "license"
    elif any(k in low for k in ("schema", "fields", "response format", "what does the api return",
                                "output format", "json format", "response structure", "answer fields",
                                "contract fields")):
        body, kind = _schema_en(), "schema"
    elif (any(k in low for k in ("api", "http", "endpoint", "batch", "jsonl", "how to call",
                                 "how can i call", "how do i call", "interface", "integrate",
                                 "rest api", "local server", "web interface", "command line",
                                 "strict json", "json response", "json"))):
        body, kind = _api_en(), "api"
    elif any(k in low for k in ("can you draw", "can you make a chart", "can you generate a chart",
                                "generate a chart", "make a chart", "draw a chart", "plot a chart",
                                "create a chart", "visualization", "can you output an image",
                                "export an image", "generate an image", "image export")):
        body, kind = _visual_en(), "visual"
    elif any(k in low for k in ("citation format", "how to cite", "how do i cite",
                                "how to reference", "reference format")):
        body, kind = _citation_en(), "citation"
    elif judge_rules.topic_en(t) is not None:
        body, kind = judge_rules.answer_en(judge_rules.topic_en(t)), "judge_rule"
    elif any(k in low for k in ("how do i use", "how to use", "how can i use", "usage guide",
                                "user guide", "usage instructions", "how do i start")):
        body, kind = _usage_en(), "usage"
    elif any(k in low for k in ("standard text", "original text", "source document", "source file",
                                "which standard", "what standard", "based on what standard")):
        body, kind = _standard_docs_en(c), "standard_docs"
    elif any(k in low for k in ("private deploy", "private deployment", "deploy privately", "on-prem",
                                "on prem", "offline", "intranet", "dependencies", "requires internet",
                                "require internet", "need internet", "network connection", "run locally",
                                "local deployment", "use it privately", "private use",
                                "self-hosted", "self hosted", "no internet", "without internet",
                                "air-gapped", "data privacy", "keeps data local", "standalone",
                                "deploy", "deployment")):
        body, kind = _deploy_en(), "deploy"
    elif any(k in low for k in ("alignment", "predicate alignment", "aligned",
                                "alignment with the standard")):
        body, kind = _alignment_en(), "alignment"
    elif any(k in low for k in ("formula", "how is travel time calculated",
                                "how is average speed calculated", "how do you calculate",
                                "calculation formula")):
        body, kind = _formula_en(t), "formula"
    elif any(k in low for k in ("how many", "number of", "size of", "knowledge base size",
                                "how big", "how large", "what is in your knowledge base")):
        body, kind = _scale_en(c), "scale"
    elif any(k in low for k in ("is your data reliable", "is this reliable", "how accurate",
                                "accurate", "hallucinate", "hallucination", "any hallucinations")):
        body, kind = _reliability_en(c), "reliability"
    elif any(k in low for k in ("who made this", "who built this", "who created this",
                                "where did this system come from", "where does this system come from",
                                "history of this system", "project background",
                                "why was this system built")):
        body, kind = _origin_en(), "origin"
    else:
        body, kind = _corpus_en(c), "corpus"
    return Answer("explain", body, None, None, (), (), "meta", 0,
                  (f"meta:kind={kind}", "lang:en"), {"meta": {"kind": kind}, "lang": "en"},
                  (), "meta", "P")


# ============================================================ 转交（英文）
_HANDOFF_EN: dict[str, dict] = {
    "prediction": {
        "kind_en": "prediction",
        "cues": (r"\bpredict(?:ion|ing)?\b", r"\bforecast(?:ing)?\b",
                 r"\bwill\b.{0,35}\b(?:be late|delayed|be delayed|delay\w*|congest\w*|jam\w*|busy|crowded)\b",
                 r"\btomorrow\b.{0,30}\b(?:traffic|congest\w*|delay\w*|jam\w*|busy)\b",
                 r"\bhow long\b.{0,20}\bdelay\w*\b", r"\bwhen\b.{0,20}\b(?:delay\w*|congest\w*)\b",
                 r"\beta\b", r"\bexpected\s+(?:delay|arrival\s+time)\b",
                 r"\barrival\s+time\s+prediction\b", r"\bdelay\s+prediction\b",
                 r"\bprobability\b.{0,25}\bdelay\b", r"\bchance\b.{0,20}\bdelay\b",
                 r"\bhow\s+long\b.{0,30}\b(?:stuck|delay\w*|congest\w*|backed\s+up)\b",
                 r"\bhow\s+long\b.{0,25}\b(?:to\s+clear|until\s+it\s+clears)\b"),
        "need": "historical operations data (arrival/departure times, delay records) + external variables such as weather/events + a calibrated forecasting model",
        "from_where": "dispatch-system logs, AFC/toll-gate records, weather and event ledgers",
        "why_not": "Prediction asks what will happen in the future, while this system only checks whether supplied values are self-consistent—it has no time series and no probabilistic model, so answering would be fabrication.",
        "instead": ["check whether given windows exceed capacity: BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?",
                    "check speeding from given speed and limit: BC section speed limit 80 km/h, T1 speed 120 km/h, is it speeding?"],
    },
    "optimization": {
        "kind_en": "optimization",
        "cues": (r"\boptimi[sz](?:e|ation|ing)\b", r"\bbest\s+(?:timetable|schedule|plan|order|way\s+to\s+schedule)\b",
                 r"\bhow\s+(?:to|should\s+i|should\s+we)\s+(?:schedule|plan|adjust|re-?plan|dispatch|allocate|optimize)\b",
                 r"\bsignal\s+(?:timing|plan)\b", r"\breschedule\b", r"\bwhich\s+(?:plan|scheme)\s+is\s+best\b",
                 r"\bchoose\s+the\s+best\s+(?:plan|scheme|alternative)\b", r"\bscheme\s+comparison\b",
                 r"\bcompare\s+(?:the\s+)?(?:plans?|schemes?|alternatives?)\b",
                 r"\btimetable\s+optimi[sz]ation\b", r"\bschedule\s+optimi[sz]ation\b",
                 r"\bminimi[sz]e\b.{0,25}\bdelay\b", r"\bimprove\s+(?:the\s+)?timetable\b",
                 r"\b(?:resource|capacity)\s+allocat(?:e|ion)\b",
                 r"\broute\s+setting\b",
                 r"\bautomatic\s+(?:route|routing|train)\s+(?:setting|planning|scheduling)\b",
                 r"\bemergency\s+(?:response\s+)?plan\b", r"\bcontingency\s+plan\b"),
        "need": "decision variables, an objective function (minimise total delay? maximise throughput?), a constraint set, and a solver",
        "from_where": "timetable-planning software, optimisation solvers (MILP/CP), or empirical rule bases",
        "why_not": "This system only enumerates orderings on a very small single-track example (≤8 trains) to minimise total delay; it does not plan a whole line or choose your objective—that is an operational decision, not fact checking.",
        "instead": ["check compliance of a plan: BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?",
                    "check a headway constraint: BC section minimum headway 3 minutes, T1 [0,3), T2 [4,8), is the minimum headway satisfied?"],
    },
    "realtime": {
        "kind_en": "real-time status",
        "cues": (r"\breal[- ]?time\b", r"\blive\s+(?:status|data|occupancy|trains?|feed|updates?)\b",
                 r"\bis\s+the\s+(?:live|current)\s+data\b",
                 r"\bhow many trains\b.{0,20}\b(?:now|currently|on the line|running|operating|in service)\b",
                 r"\bcurrently\b.{0,20}\b(?:running|on the line|in service|operating)\b",
                 r"\bcurrent\s+(?:status|trains?|situation|delay|occupancy|running)\b",
                 r"\bright now\b.{0,20}\b(?:train|line|traffic)\b",
                 r"\bnow\b.{0,20}\b(?:delayed|running|congested)\b",
                 r"\bhow\s+many\s+trains\s+(?:are\s+)?(?:on\s+the\s+line|on\s+the\s+track|running|in\s+service)\b",
                 r"\b(?:traffic|live|video|surveillance)\s+camera\w*\b", r"\bcctv\b",
                 r"\bvideo\s+surveillance\b"),
        "need": "a real-time data feed (train positions, signal states, occupancy states) plus update frequency and latency conventions",
        "from_where": "centralised traffic control (CTC), signalling systems, on-board positioning",
        "why_not": "This system's knowledge is static clauses plus the facts you supply; it has no data stream. It can compute a conclusion for the windows you give, but it does not know how many trains are on the line right now.",
        "instead": ["give me the current occupancy and I will check it: BC section capacity 2, T1 [8,9), T2 [9,10), is it over capacity?"],
    },
    "data_request": {
        "kind_en": "external data / dataset",
        "cues": (r"\bgive\s+me\b.{0,20}\bdata\b", r"\bprovide\b.{0,20}\bdata\b", r"\bdownload\s+data\b",
                 r"\bexport\s+data\b", r"\braw\s+data\b", r"\bdataset\b", r"\bdata\s+set\b",
                 r"\bprovincial\b.{0,20}\b(?:data|statistics)\b",
                 r"\bobservation\s+data\b", r"\btraffic\s+volume\s+data\b", r"\bgive\s+me\s+the\s+data\b",
                 r"\bcan\s+i\s+(?:get|have|download|access)\b.{0,25}\b(?:stats?|statistics|data|dataset|records)\b",
                 r"\bshare\b.{0,20}\bdata\b", r"\btraffic\s+statistics\b", r"\bflow\s+data\b",
                 r"\bvolume\s+data\b", r"\btraffic\s+records\b"),
        "need": "provincial traffic-volume observations (fields, time resolution, statistical caliber, version) plus licensing and update conventions",
        "from_where": "transport-authority statistical yearbooks, road-network detector platforms, toll-gate / gantry records and similar business systems",
        "why_not": "This system carries only rule clauses and local example data—no provincial observation dataset, and no web crawling. If it cannot give the data, it says so; it will not fabricate a table.",
        "instead": ["ask what data this system has: \"where does your data come from\"",
                    "check capacity from observations you hold: BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?"],
    },
    "cost": {
        "kind_en": "cost / benefit estimation",
        "cues": (r"\bcost[- ]benefit\b", r"\breturn\s+on\s+investment\b", r"\broi\b",
                 r"\bhow\s+much\b.{0,30}\b(?:save|savings?|cost|money|budget)\b",
                 r"\bsave\s+money\b", r"\bcut\s+costs?\b",
                 r"\bcost\s+(?:estimate|estimation|analysis|saving)\b",
                 r"\bis\s+(?:it|this|that)\s+(?:cost[- ])?(?:effective|worth\s+it)\b",
                 r"\beconomic\s+benefit\b", r"\baffordable\b"),
        "need": "unit costs (labour / equipment / energy / delay), a baseline and a comparison scenario, plus the evaluation period and discount convention",
        "from_where": "finance and operations ledgers, procurement prices, project feasibility studies—not this knowledge base",
        "why_not": "Cost-benefit estimation needs your price and baseline assumptions. This system only checks whether supplied numbers are self-consistent; inventing a saving figure would be fabrication.",
        "instead": ["check the operational part I can do: BC section capacity 2, T1 [0,8), T2 [6,10), is it over capacity?",
                    "ask what this system can do: \"What can you do?\""],
    },
    "other_domain": {
        "kind_en": "another professional domain (outside transport)",
        "cues": (r"\bmedical\s+(?:case|diagnosis|advice|treatment)\b", r"\bmedical\b",
                 r"\bdiagnos\w+\b", r"\bpatient\w*\b", r"\bsymptom\w*\b", r"\bprescri\w+\b",
                 r"\bvegetable\s+prices?\b", r"\bsell\s+vegetables?\b", r"\bvegetable\b",
                 r"\bgrocery\s+prices?\b", r"\baccessible\s+(?:travel|transportation|transit)\b",
                 r"\baccessibility\b", r"\bwheelchair\b", r"\blegal\s+(?:advice|case)\b",
                 r"\bfinancial\s+(?:advice|planning)\b"),
        "need": "— (not missing data: this is outside the transport-clause domain this prototype covers)",
        "from_where": "the relevant professional body of knowledge, licensed practitioners or a domain-specific system",
        "why_not": "This system only carries transport clauses, terms and checkable examples. Answering medical, legal, financial or other-domain questions would go beyond its evidence and risk fabrication.",
        "instead": ["ask a transport definition: \"What is minimum headway?\"",
                    "ask about capabilities: \"What can you do?\""],
    },
    "chitchat": {
        "kind_en": "open-ended chat / subjective evaluation",
        "cues": (r"\bwrite\b.{0,20}\b(?:poem|story|copy|essay|joke|article|report|letter|email|song|novel|script|blog)\b",
                 r"\btell\s+me\s+a\s+joke\b", r"\btranslate\b", r"\bwhat\s+do\s+you\s+think\b",
                 r"\bhow\s+do\s+you\s+feel\b", r"\bhow\s+are\s+you\b",
                 r"\b(?:weather|rain|raining|snow|sunny)\b", r"\bchat\s+with\s+me\b", r"\bwrite\s+me\b",
                 r"\bstory\b", r"\bwho\s+won\b", r"\brecommend\b.{0,20}\b(?:movie|book|restaurant|food|place)\b",
                 r"\bshould\s+(?:my\s+)?(?:kid|child|son|daughter|children|kids)\s+study\b",
                 r"\bis\s+(?:studying\s+)?transportation\s+useful\b",
                 r"\bstud(?:y|ying)\s+transportation\b.{0,25}\b(?:useful|worth)\b"),
        "need": "— (not missing data: this kind of question has no checkable right/wrong answer)",
        "from_where": "a general-purpose conversational model",
        "why_not": "This system only makes checkable judgements: a conclusion either points to a clause and line, or is recomputable, or states what is missing. Subjective evaluation and creative writing have no truth value to verify.",
        "instead": ["ask a definition: \"What is a train?\" / \"What is an occupancy window?\"",
                    "ask about capabilities: \"What can you do?\""],
    },
    "boundary": {
        "kind_en": "capability boundary (can it replace people)",
        "cues": (r"\breplace\s+(?:the\s+)?(?:dispatcher|dispatchers|humans?|operators?|staff|workers?)\b",
                 r"\btake\s+over\b.{0,20}\b(?:dispatch|operations?|control)\b",
                 r"\bcan\s+(?:you|it|this\s+system)\s+replace\b",
                 r"\bwill\s+(?:you|it|this\s+system|ai)\s+replace\b",
                 r"\bwithout\s+(?:a\s+)?dispatchers?\b",
                 r"\breplace\s+(?:a\s+)?dispatcher\b"),
        "need": "— (not missing data: this system has no live feed and does not forecast or re-plan timetables)",
        "from_where": "live data lives in CTC / signalling systems; timetable planning lives in scheduling software—this system connects to neither",
        "why_not": "It only makes four kinds of checkable judgement: capacity / minimum headway / speeding / topology reachability. A conclusion says whether the numbers and constraint you supplied are self-consistent—not what is happening on the line now, and it does not plan timetables for you.",
        "instead": ["ask what it can do: \"What can you do?\"",
                    "give occupancy and let it check: BC section capacity 2, T1 [8,9), T2 [9,10), is it over capacity?"],
    },
    "transfer_time": {
        "kind_en": "transfer-time calculation",
        "cues": (r"\btransfer\s+(?:time|duration|walking\s+time)\b", r"\bhow\s+long\b.{0,20}\btransfer\b",
                 r"\bwalking\s+time\b.{0,20}\btransfer\b", r"\btransfer\b.{0,20}\bhow\s+long\b",
                 r"\btime\s+to\s+transfer\b", r"\btransfer\s+takes?\b",
                 r"\bplatform\s+change\s+time\b"),
        "need": "walking distance/time between platforms (station layout and walking facilities), waiting time, connecting service times and headways, transfer-station layout",
        "from_where": "hub/station layout drawings and pedestrian simulations, bus and rail timetables, AFC card records",
        "why_not": "This system only judges capacity / minimum headway / speeding / topology reachability; transfer time is travel-time modelling—forcing an average walking speed would produce a falsely precise number.",
        "instead": ["ask a definition: \"What is transfer?\"",
                    "check a headway from given windows: BC section minimum headway 3 minutes, T1 [0,3), T2 [4,8), is it satisfied?"],
    },
    "reachability": {
        "kind_en": "path reachability",
        "cues": (r"\bplan\s+a\s+route\b", r"\broute\s+planning\b", r"\bnavigat(?:e|ion)\b",
                 r"\bhow\s+(?:do\s+i|to|can\s+i)\s+get\s+to\b", r"\bfind\s+(?:me\s+)?a\s+route\b",
                 r"\bwhich\s+route\b", r"\bgive\s+me\s+directions\b"),
        "need": "the complete list of running sections (all known edges) + origin and destination; for a direct edge, write the declared section",
        "from_where": "line asset registers, station/turnout topology drawings, timetable infrastructure data",
        "why_not": "Without a section list this system does not guess: reachability is a deterministic BFS only over the supplied edge set. Treating 'A—B and B—C are adjacent' as 'A—C has a direct edge' would also give a wrong conclusion.",
        "instead": ["give the list and ask reachability: \"Running sections: A—B, B—C; can A reach C?\"",
                    "check a direct edge: \"Running sections: A—B, B—C; is A—C a declared section?\""],
    },
}


def _handoff_cue_en(t: str, kind: str) -> str:
    for pat in _HANDOFF_EN[kind]["cues"]:
        m = re.search(pat, t, re.I)
        if m:
            return m.group(0).strip()
    return _HANDOFF_EN[kind]["kind_en"]


def detect_handoff_en(text: str) -> str | None:
    t = (text or "").strip()
    if not t:
        return None
    # 不再用「含数字就拒」：调用方已先把登记过的判定/计算题翻译走；
    # 这里剩下来的数字多是「line 1」「tomorrow 8:00」这类转交语境。
    for kind, spec in _HANDOFF_EN.items():
        for pat in spec["cues"]:
            if re.search(pat, t, re.I):
                return kind
    return None


def answer_handoff_en(kind: str, text: str, Answer):
    spec = _HANDOFF_EN[kind]
    cue = _handoff_cue_en(text, kind)
    if kind == "boundary":
        head = f"'{cue}' cannot be answered with a 'yes'"
    else:
        head = f"I do not do '{cue}', but I can say where to look"
    lines = [
        f"{head} — this belongs to the '{spec['kind_en']}' category.",
        "",
        f"What is missing: {spec['need']}",
        f"Where it usually comes from: {spec['from_where']}",
        f"Why this is not unwillingness: {spec['why_not']}",
        "",
        "This system only judges four classes: capacity / minimum headway / speeding / topology reachability—"
        "everything else is not guessed.",
        "The small part of the same task I can answer:",
    ]
    for eg in spec["instead"]:
        lines.append(f"   · {eg}")
    lines += ["", "Tip: rewrite the question as 'given these numbers and this constraint, does it hold / what is the result?' "
                  "and I can give a sourced or recomputable conclusion."]
    payload = {
        "kind": kind, "kind_cn": spec["kind_en"], "need": spec["need"],
        "from_where": spec["from_where"], "why_not": spec["why_not"],
        "instead": list(spec["instead"]), "cue": cue, "lang": "en",
    }
    return Answer("refuse", "\n".join(lines), "NOT_APPLICABLE", None,
                  ("handoff",), (), "handoff", 0,
                  (f"handoff:kind={kind}", "lang:en"), {"handoff": payload}, (),
                  "handoff", "D")