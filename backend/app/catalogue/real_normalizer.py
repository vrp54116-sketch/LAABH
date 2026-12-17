"""Read-only normalizer bridging the transferred `laabh-data/` workspace into
an isolated `generated/real-runtime/` directory conforming to LAABH v1.

`laabh-data/` is never modified; generated normalized files live separately
under `generated/real-runtime/`.
"""

from __future__ import annotations

import ast
import csv
import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from app.catalogue.adapters import default_project_root

_REGISTRY_HEADER: tuple[str, ...] = (
    "source_id",
    "publisher",
    "title",
    "jurisdiction",
    "landing_url",
    "final_url",
    "type",
    "language",
    "publication_date",
    "effective_period",
    "accessed_at",
    "access_status",
    "reuse_notes",
    "content_hash",
)

_EVIDENCE_ID_ALIASES: dict[str, list[str]] = {
    "EV-MH-DTE-001": ["EVID-MH-RAJARSHI-ELIG", "EVID-MH-RAJARSHI-AMT"],
    "EV-MH-DTE-002": ["EVID-MH-PANJBARAO-ELIG", "EVID-MH-PANJBARAO-AMT"],
}

_REQUIREMENT_MAP: dict[str, str] = {
    "required": "mandatory",
    "alternative": "conditional",
    "mandatory": "mandatory",
    "conditional": "conditional",
    "optional": "optional",
}

_EXTRA_QUESTIONS: list[dict[str, Any]] = [
    {
        "question_id": "Q-CAT-001",
        "field": "social_category",
        "labels": {
            "en": "Which social or reservation category applies to you?",
            "hi": "आप किस सामाजिक या आरक्षण श्रेणी में आते हैं?",
            "hi-Latn": "Aap kis samajik ya arakshan category mein aate hain?",
        },
        "options": [
            {"id": "SC", "labels": {"en": "SC (Scheduled Caste)", "hi": "अनुसूचित जाति (SC)", "hi-Latn": "SC"}},
            {"id": "ST", "labels": {"en": "ST (Scheduled Tribe)", "hi": "अनुसूचित जनजाति (ST)", "hi-Latn": "ST"}},
            {"id": "OBC", "labels": {"en": "OBC (Other Backward Class)", "hi": "अन्य पिछड़ा वर्ग (OBC)", "hi-Latn": "OBC"}},
            {"id": "EBC", "labels": {"en": "EBC (Economically Backward Class)", "hi": "आर्थिक रूप से पिछड़ा वर्ग (EBC)", "hi-Latn": "EBC"}},
            {"id": "EWS", "labels": {"en": "EWS (Economically Weaker Section)", "hi": "आर्थिक रूप से कमजोर वर्ग (EWS)", "hi-Latn": "EWS"}},
            {"id": "SEBC", "labels": {"en": "SEBC (Socially & Educationally Backward)", "hi": "सामाजिक एवं शैक्षिक रूप से पिछड़ा (SEBC)", "hi-Latn": "SEBC"}},
            {"id": "General", "labels": {"en": "General", "hi": "सामान्य (General)", "hi-Latn": "General"}},
        ],
        "why": {
            "en": "Several scholarships and post-matric fee reimbursements are targeted by social or economic category.",
            "hi": "कई छात्रवृत्तियाँ और शुल्क प्रतिपूर्ति योजनाएँ सामाजिक या आर्थिक श्रेणी के आधार पर होती हैं।",
            "hi-Latn": "Kai scholarships samajik ya aarthik category ke aadhar par hoti hain.",
        },
    },
    {
        "question_id": "Q-GENDER-001",
        "field": "applicant_gender",
        "labels": {
            "en": "What is the applicant's gender?",
            "hi": "आवेदक का लिंग क्या है?",
            "hi-Latn": "Aavedak ka gender kya hai?",
        },
        "options": [
            {"id": "female", "labels": {"en": "Female", "hi": "महिला", "hi-Latn": "Female / Mahila"}},
            {"id": "male", "labels": {"en": "Male", "hi": "पुरुष", "hi-Latn": "Male / Purush"}},
            {"id": "other", "labels": {"en": "Other", "hi": "अन्य", "hi-Latn": "Other"}},
        ],
        "why": {
            "en": "Some welfare transfers and scholarships are reserved for women applicants or primary female caretakers.",
            "hi": "कुछ कल्याण और छात्रवृत्ति योजनाएँ केवल महिला आवेदकों के लिए होती हैं।",
            "hi-Latn": "Kuch yojanaen sirf mahila aavedakon ke liye hoti hain.",
        },
    },
]

_STATE_LABELS: dict[str, dict[str, str]] = {
    "Andhra Pradesh": {"en": "Andhra Pradesh", "hi": "आंध्र प्रदेश", "hi-Latn": "Andhra Pradesh"},
    "Assam": {"en": "Assam", "hi": "असम", "hi-Latn": "Assam"},
    "Chhattisgarh": {"en": "Chhattisgarh", "hi": "छत्तीसगढ़", "hi-Latn": "Chhattisgarh"},
    "Dadra and Nagar Haveli and Daman and Diu": {
        "en": "Dadra and Nagar Haveli and Daman and Diu",
        "hi": "दादरा और नगर हवेली तथा दमन और दीव",
        "hi-Latn": "Dadra and Nagar Haveli and Daman and Diu",
    },
    "Goa": {"en": "Goa", "hi": "गोवा", "hi-Latn": "Goa"},
    "Gujarat": {"en": "Gujarat", "hi": "गुजरात", "hi-Latn": "Gujarat"},
    "Haryana": {"en": "Haryana", "hi": "हरियाणा", "hi-Latn": "Haryana"},
    "Himachal Pradesh": {"en": "Himachal Pradesh", "hi": "हिमाचल प्रदेश", "hi-Latn": "Himachal Pradesh"},
    "Jammu and Kashmir": {"en": "Jammu and Kashmir", "hi": "जम्मू और कश्मीर", "hi-Latn": "Jammu and Kashmir"},
    "Jharkhand": {"en": "Jharkhand", "hi": "झारखंड", "hi-Latn": "Jharkhand"},
    "Karnataka": {"en": "Karnataka", "hi": "कर्नाटक", "hi-Latn": "Karnataka"},
    "Kerala": {"en": "Kerala", "hi": "केरल", "hi-Latn": "Kerala"},
    "Ladakh": {"en": "Ladakh", "hi": "लद्दाख", "hi-Latn": "Ladakh"},
    "Madhya Pradesh": {"en": "Madhya Pradesh", "hi": "मध्य प्रदेश", "hi-Latn": "Madhya Pradesh"},
    "Maharashtra": {"en": "Maharashtra", "hi": "महाराष्ट्र", "hi-Latn": "Maharashtra"},
    "Meghalaya": {"en": "Meghalaya", "hi": "मेघालय", "hi-Latn": "Meghalaya"},
    "Nagaland": {"en": "Nagaland", "hi": "नागालैंड", "hi-Latn": "Nagaland"},
    "Puducherry": {"en": "Puducherry", "hi": "पुडुचेरी", "hi-Latn": "Puducherry"},
    "Punjab": {"en": "Punjab", "hi": "पंजाब", "hi-Latn": "Punjab"},
    "Rajasthan": {"en": "Rajasthan", "hi": "राजस्थान", "hi-Latn": "Rajasthan"},
    "Tamil Nadu": {"en": "Tamil Nadu", "hi": "तमिलनाडु", "hi-Latn": "Tamil Nadu"},
    "Telangana": {"en": "Telangana", "hi": "तेलंगाना", "hi-Latn": "Telangana"},
    "Tripura": {"en": "Tripura", "hi": "त्रिपुरा", "hi-Latn": "Tripura"},
    "Uttar Pradesh": {"en": "Uttar Pradesh", "hi": "उत्तर प्रदेश", "hi-Latn": "Uttar Pradesh"},
    "Uttarakhand": {"en": "Uttarakhand", "hi": "उत्तराखंड", "hi-Latn": "Uttarakhand"},
    "West Bengal": {"en": "West Bengal", "hi": "पश्चिम बंगाल", "hi-Latn": "West Bengal"},
}


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def _normalize_date_str(value: str | None) -> str | None:
    if value is None:
        return None
    if "T" in value:
        normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
        return datetime.fromisoformat(normalized).date().isoformat()
    return value


def _extract_sources_from_scripts(data_root: Path) -> dict[str, dict[str, str]]:
    """Extract literal source dicts defined in laabh-data/scripts/build_*.py."""
    extracted: dict[str, dict[str, str]] = {}
    scripts_dir = data_root / "scripts"
    if not scripts_dir.is_dir():
        return extracted

    for script_path in sorted(scripts_dir.glob("build_*.py")):
        try:
            tree = ast.parse(script_path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                keys = [
                    k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else None
                    for k in node.keys
                ]
                if "source_id" in keys and ("final_url" in keys or "landing_url" in keys):
                    entry: dict[str, str] = {}
                    for k_node, v_node in zip(node.keys, node.values):
                        if isinstance(k_node, ast.Constant) and isinstance(k_node.value, str):
                            if isinstance(v_node, ast.Constant) and isinstance(v_node.value, str):
                                entry[k_node.value] = v_node.value
                    sid = entry.get("source_id")
                    if sid and (entry.get("final_url") or entry.get("landing_url")):
                        entry.setdefault("final_url", entry.get("landing_url", ""))
                        extracted[sid] = entry
    return extracted


def _infer_missing_sources(
    missing_ids: set[str],
    schemes: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    script_sources: dict[str, dict[str, str]],
) -> list[dict[str, str]]:
    """Recover missing source registry rows strictly from laabh-data artifacts."""
    rows: list[dict[str, str]] = []
    for sid in sorted(missing_ids):
        if sid in script_sources:
            row = dict(script_sources[sid])
            rows.append({col: row.get(col, "") for col in _REGISTRY_HEADER})
            continue

        # Recover URL from scheme apply_url or evidence locator for central/remaining sources
        url = ""
        title = sid
        publisher = ""
        jurisdiction = ""
        for scheme in schemes:
            if sid in scheme.get("source_ids", []):
                url = scheme.get("apply_url") or url
                publisher = scheme.get("owner") or publisher
                jurs = scheme.get("jurisdictions") or []
                jurisdiction = "Central" if scheme.get("level") == "central" else (jurs[0] if jurs else "")
                title = f"{sid} ({scheme.get('official_name', '')})"
                break
        if not url:
            for ev in evidence:
                if ev.get("source_id") == sid and str(ev.get("locator", "")).startswith(("http://", "https://")):
                    url = ev["locator"]
                    break
        if url:
            rows.append({
                "source_id": sid,
                "publisher": publisher,
                "title": title,
                "jurisdiction": jurisdiction,
                "landing_url": url,
                "final_url": url,
                "type": "portal",
                "language": "en",
                "publication_date": "",
                "effective_period": "",
                "accessed_at": "",
                "access_status": "accessible",
                "reuse_notes": "Recovered from laabh-data scheme/evidence record",
                "content_hash": "",
            })
    return rows


def _resolve_evidence_ids(ids: list[str]) -> list[str]:
    out: list[str] = []
    for eid in ids:
        mapped = _EVIDENCE_ID_ALIASES.get(eid)
        if mapped:
            for m in mapped:
                if m not in out:
                    out.append(m)
        elif eid not in out:
            out.append(eid)
    return out


def prepare_real_runtime(
    project_root: Path | None = None,
    *,
    output_dir: Path | None = None,
) -> Path:
    """Read-only normalization of `laabh-data/` into `generated/real-runtime/`."""
    root = (project_root or default_project_root()).resolve()
    data_root = root / "laabh-data"
    if not data_root.is_dir():
        raise FileNotFoundError(f"laabh-data directory not found at {data_root}")

    target_dir = (output_dir or (root / "generated" / "real-runtime")).resolve()

    canonical_path = data_root / "staging" / "canonical.json"
    rules_path = data_root / "eligibility" / "rules.json"
    questions_path = data_root / "questions" / "question-bank.json"
    checklists_path = data_root / "documents" / "checklists.json"
    registry_path = data_root / "sources" / "registry.csv"
    evidence_path = data_root / "sources" / "evidence.jsonl"
    retrieval_path = data_root / "multilingual" / "retrieval.jsonl"
    entries_path = data_root / "multilingual" / "entries.jsonl"

    raw_schemes: list[dict[str, Any]] = json.loads(canonical_path.read_text(encoding="utf-8"))
    raw_rules: list[dict[str, Any]] = json.loads(rules_path.read_text(encoding="utf-8"))
    raw_questions: list[dict[str, Any]] = json.loads(questions_path.read_text(encoding="utf-8"))
    raw_checklists: list[dict[str, Any]] = json.loads(checklists_path.read_text(encoding="utf-8"))

    with registry_path.open("r", encoding="utf-8", newline="") as handle:
        raw_registry = list(csv.DictReader(handle))

    raw_evidence: list[dict[str, Any]] = [
        json.loads(line)
        for line in evidence_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    # Prefer retrieval.jsonl when non-empty; otherwise read multilingual/entries.jsonl
    ret_lines = [
        line for line in retrieval_path.read_text(encoding="utf-8").splitlines() if line.strip()
    ] if retrieval_path.is_file() else []
    if not ret_lines and entries_path.is_file():
        ret_lines = [
            line for line in entries_path.read_text(encoding="utf-8").splitlines() if line.strip()
        ]
    raw_retrieval = [json.loads(line) for line in ret_lines]

    # 1. Normalize schemes (preserve pending status; never fabricate verified status)
    canonical_ids = {item["scheme_id"] for item in raw_schemes}

    # Normalize rules & checklists first to collect back-links
    normalized_rules: list[dict[str, Any]] = []
    rules_by_scheme: dict[str, list[str]] = {}
    for rule in raw_rules:
        item = dict(rule)
        item["evidence_ids"] = _resolve_evidence_ids(list(item.get("evidence_ids", [])))
        normalized_rules.append(item)
        rules_by_scheme.setdefault(item["scheme_id"], []).append(item["rule_id"])

    normalized_checklists: list[dict[str, Any]] = []
    docs_by_scheme: dict[str, list[str]] = {}
    for doc in raw_checklists:
        item = dict(doc)
        item["evidence_ids"] = _resolve_evidence_ids(list(item.get("evidence_ids", [])))
        req = item.get("requirement")
        if req in _REQUIREMENT_MAP:
            item["requirement"] = _REQUIREMENT_MAP[req]
        normalized_checklists.append(item)
        docs_by_scheme.setdefault(item["scheme_id"], []).append(item["document_id"])

    normalized_schemes: list[dict[str, Any]] = []
    for scheme in raw_schemes:
        item = dict(scheme)
        item["checked_at"] = _normalize_date_str(item.get("checked_at"))
        for arr_key in (
            "aliases",
            "jurisdictions",
            "categories",
            "needs",
            "apply_steps",
            "source_ids",
            "issues",
        ):
            if item.get(arr_key) is None:
                item[arr_key] = []
        existing_rules = list(item.get("rule_ids") or [])
        for rid in rules_by_scheme.get(item["scheme_id"], ()):
            if rid not in existing_rules:
                existing_rules.append(rid)
        item["rule_ids"] = existing_rules

        existing_docs = list(item.get("documents") or [])
        for did in docs_by_scheme.get(item["scheme_id"], ()):
            if did not in existing_docs:
                existing_docs.append(did)
        item["documents"] = existing_docs
        normalized_schemes.append(item)

    normalized_schemes.sort(key=lambda s: s["scheme_id"])

    # 2. Deduplicate evidence and keep rows linked to canonical schemes
    dedup_evidence: dict[str, dict[str, Any]] = {}
    scheme_locators: dict[str, str] = {}
    for ev in raw_evidence:
        sid = ev.get("scheme_id") or ""
        if sid in canonical_ids and ev.get("locator"):
            scheme_locators.setdefault(sid, str(ev["locator"]))
    for ev in raw_evidence:
        sid = ev.get("scheme_id") or ""
        if not sid or sid not in canonical_ids:
            continue
        item = dict(ev)
        if "locator" not in item or item["locator"] is None:
            item["locator"] = scheme_locators.get(sid, "")
        if not item.get("field"):
            eid_str = str(item.get("evidence_id", ""))
            if eid_str.endswith("-AMT"):
                item["field"] = "benefit_amount"
            elif eid_str.endswith("-ELIG"):
                item["field"] = "eligibility_text"
            else:
                item["field"] = "general"
        dedup_evidence[item["evidence_id"]] = item
    normalized_evidence = list(dedup_evidence.values())

    # 3. Complete source registry from existing registry + script/scheme URLs (read-only)
    reg_by_id: dict[str, dict[str, str]] = {
        row["source_id"]: {col: row.get(col, "") for col in _REGISTRY_HEADER}
        for row in raw_registry
        if row.get("source_id")
    }
    referenced_sources: set[str] = set()
    for scheme in normalized_schemes:
        referenced_sources.update(scheme.get("source_ids", []))
    for ev in normalized_evidence:
        if ev.get("source_id"):
            referenced_sources.add(ev["source_id"])

    missing_sources = referenced_sources - set(reg_by_id.keys())
    if missing_sources:
        script_sources = _extract_sources_from_scripts(data_root)
        for row in _infer_missing_sources(
            missing_sources, normalized_schemes, normalized_evidence, script_sources
        ):
            reg_by_id[row["source_id"]] = row

    normalized_registry = [reg_by_id[sid] for sid in sorted(reg_by_id.keys())]

    # 4. Normalize question bank: keep existing questions, strip duplicate unsure control,
    #    ensure Q-STATE-001 covers all jurisdictions in canonical.json, and add Q-CAT-001 / Q-GENDER-001.
    normalized_questions: list[dict[str, Any]] = []
    seen_qids: set[str] = set()
    for q in raw_questions:
        item = dict(q)
        opts = [opt for opt in item.get("options", []) if opt.get("id") != "unsure"]
        if item.get("question_id") == "Q-STATE-001":
            existing_opt_ids = {opt["id"] for opt in opts}
            for jur in sorted(_STATE_LABELS.keys()):
                if jur not in existing_opt_ids:
                    opts.append({"id": jur, "labels": _STATE_LABELS[jur]})
                    existing_opt_ids.add(jur)
        item["options"] = opts
        normalized_questions.append(item)
        seen_qids.add(item["question_id"])

    for extra_q in _EXTRA_QUESTIONS:
        if extra_q["question_id"] not in seen_qids:
            normalized_questions.append(extra_q)
            seen_qids.add(extra_q["question_id"])

    # 5. Filter multilingual retrieval entries to canonical schemes
    normalized_retrieval = [
        row for row in raw_retrieval if row.get("scheme_id") in canonical_ids
    ]

    # Write all 7 normalized files into target_dir
    _atomic_write_text(
        target_dir / "schemes.json",
        json.dumps(normalized_schemes, ensure_ascii=False, indent=2) + "\n",
    )
    _atomic_write_text(
        target_dir / "eligibility" / "rules.json",
        json.dumps(normalized_rules, ensure_ascii=False, indent=2) + "\n",
    )
    _atomic_write_text(
        target_dir / "questions" / "question-bank.json",
        json.dumps(normalized_questions, ensure_ascii=False, indent=2) + "\n",
    )
    _atomic_write_text(
        target_dir / "documents" / "checklists.json",
        json.dumps(normalized_checklists, ensure_ascii=False, indent=2) + "\n",
    )

    csv_buf = []
    # Use csv.DictWriter into StringIO
    import io
    sio = io.StringIO(newline="")
    writer = csv.DictWriter(sio, fieldnames=list(_REGISTRY_HEADER))
    writer.writeheader()
    writer.writerows(normalized_registry)
    _atomic_write_text(target_dir / "sources" / "registry.csv", sio.getvalue())

    _atomic_write_text(
        target_dir / "sources" / "evidence.jsonl",
        "\n".join(json.dumps(row, ensure_ascii=False) for row in normalized_evidence) + "\n",
    )
    _atomic_write_text(
        target_dir / "multilingual" / "retrieval.jsonl",
        "\n".join(json.dumps(row, ensure_ascii=False) for row in normalized_retrieval) + "\n",
    )

    return target_dir


def main() -> int:
    target = prepare_real_runtime()
    print(f"Prepared normalized real runtime at {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
