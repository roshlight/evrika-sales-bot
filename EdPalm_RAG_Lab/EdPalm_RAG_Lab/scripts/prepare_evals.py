"""Compile fixed, manually authored retrieval labels. No models or network access.

Run ``python -m scripts.prepare_evals`` then ``python -m scripts.prepare_evals --check``.
The input TSVs, not retrieval results, are the sole source of labels.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "edpalm_rag_v1" / "edpalm_rag_v1"
EVALS = ROOT / "evals"
QUERIES_FILENAME = "retrieval_queries.jsonl"
LABEL_STATUS = "provisional_human_review"
VERSION = "edpalm-retrieval-v1"
SUFFICIENCIES = {"full", "partial", "limitation_only", "no_evidence", "event_only", "policy_only"}
FILTER_KEYS = {"grade", "country", "market", "academic_year", "tariff"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_tsv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    require(all(None not in row and None not in row.values() for row in rows), f"Malformed TSV: {path}")
    return rows


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def jsonl_bytes(rows: list[dict]) -> bytes:
    return ("\n".join(json.dumps(row, ensure_ascii=False, sort_keys=True) for row in rows) + "\n").encode("utf-8")


def make_record(label: dict, identifier: str, query: str, context: str, origin: dict) -> dict:
    groups = [part.split("|") for part in label["evidence"].split("+") if part]
    expected = [group[0] for group in groups]
    alternatives = [cid for group in groups for cid in group[1:]]
    limitations = [cid for cid in label["limitations"].split(",") if cid]
    alternatives = list(dict.fromkeys(alternatives + limitations))
    return {
        "id": identifier,
        "group_id": label["group_id"],
        "split": "",
        "query": query,
        "context": context,
        "filters": json.loads(label["filters"]),
        "expected_ids": expected,
        "alternative_ids": alternatives,
        "required_groups": groups,
        "answerable": label["sufficiency"] == "full",
        "category": label["category"],
        "sufficiency": label["sufficiency"],
        "label_status": LABEL_STATUS,
        "origin": origin,
        "label_reason": label["rationale"],
        "supporting_only_ids": limitations,
    }


def assign_splits(rows: list[dict]) -> None:
    """Select exactly 63 heldout rows by whole groups, independent of labels/results.

    Subset-sum visits group IDs in SHA256(version + group) order. The first
    reachable subset is fixed. No stratification by answerability or model scores.
    """
    sizes = Counter(row["group_id"] for row in rows)
    order = sorted(sizes, key=lambda group: digest(f"{VERSION}:{group}".encode()))
    subsets: dict[int, tuple[str, ...]] = {0: ()}
    for group in order:
        for size, selected in list(subsets.items()):
            candidate = size + sizes[group]
            if candidate <= 63 and candidate not in subsets:
                subsets[candidate] = selected + (group,)
    require(63 in subsets, "Cannot reach 63 heldout queries without splitting groups")
    heldout_groups = set(subsets[63])
    for row in rows:
        row["split"] = "heldout" if row["group_id"] in heldout_groups else "tune"


def validate(rows: list[dict], chunks: dict[str, dict], controls: list[dict], authored: list[dict]) -> dict:
    require(len(rows) == 180, f"Expected 180 queries, got {len(rows)}")
    require(len(controls) == 69, "Expected all 69 source controls")
    require(len({row['id'] for row in rows}) == len(rows), "Duplicate query ID")
    semantic = {cid for cid, chunk in chunks.items() if chunk["retrieval_mode"] == "semantic"}
    anchors = [row["anchor"] for row in authored if not row["anchor"].startswith("OOD")]
    require(len(anchors) == len(set(anchors)) and set(anchors) == semantic, "Each semantic chunk needs exactly one authored anchor")
    splits: dict[str, set[str]] = defaultdict(set)
    unique_queries: set[tuple[str, str]] = set()
    covered: set[str] = set()
    substantive: set[str] = set()
    mandatory = {
        "id", "group_id", "split", "query", "context", "filters", "expected_ids", "alternative_ids",
        "required_groups", "answerable", "category", "sufficiency", "label_status", "origin",
    }
    for row in rows:
        tag = row["id"]
        require(mandatory <= row.keys(), f"{tag}: missing schema keys")
        for key in ("id", "group_id", "query", "category", "label_reason"):
            require(isinstance(row[key], str) and bool(row[key].strip()), f"{tag}: empty {key}")
        require(isinstance(row["context"], str), f"{tag}: context is not a string")
        require(row["split"] in {"tune", "heldout"}, f"{tag}: invalid split")
        require(row["sufficiency"] in SUFFICIENCIES, f"{tag}: invalid sufficiency")
        require(type(row["answerable"]) is bool, f"{tag}: answerable must be bool")
        require(row["answerable"] == (row["sufficiency"] == "full"), f"{tag}: answerability disagreement")
        require(row["label_status"] == LABEL_STATUS, f"{tag}: labels must remain provisional")
        require(isinstance(row["origin"], dict) and row["origin"]["label_method"] == "manual_source_reading_no_retrieval_feedback", f"{tag}: missing provenance")
        filters = row["filters"]
        require(isinstance(filters, dict) and set(filters) <= FILTER_KEYS, f"{tag}: unexpected filter")
        if "grade" in filters:
            require(type(filters["grade"]) is int and 1 <= filters["grade"] <= 11, f"{tag}: invalid grade")
        for key in set(filters) - {"grade"}:
            require(isinstance(filters[key], str) and bool(filters[key]), f"{tag}: invalid {key}")
        if "market" in filters:
            require(filters["market"] in {"RU", "INTL"}, f"{tag}: invalid market")
            require(filters["market"] in row["query"] + row["context"], f"{tag}: market not explicitly selected")
        all_ids: set[str] = set()
        for key in ("expected_ids", "alternative_ids", "supporting_only_ids"):
            ids = row[key]
            require(isinstance(ids, list) and all(isinstance(cid, str) for cid in ids), f"{tag}: invalid {key}")
            require(len(ids) == len(set(ids)), f"{tag}: duplicate {key}")
            all_ids.update(ids)
        require(not set(row["expected_ids"]) & set(row["alternative_ids"]), f"{tag}: expected/alternative overlap")
        require(all_ids <= semantic, f"{tag}: unknown or explicit-only references: {all_ids - semantic}")
        groups = row["required_groups"]
        require(isinstance(groups, list), f"{tag}: invalid groups")
        for group in groups:
            require(isinstance(group, list) and len(group) > 0 and len(group) == len(set(group)), f"{tag}: empty/duplicate group")
            require(set(group) <= all_ids, f"{tag}: group ID not in relevant IDs")
            for cid in group:
                scope = chunks[cid]["scope"]
                require("grade" not in filters or not scope["grades"] or filters["grade"] in scope["grades"], f"{tag}: filter excludes necessary {cid}")
                require("market" not in filters or filters["market"] in scope["markets"], f"{tag}: market excludes necessary {cid}")
        require(row["expected_ids"] == [group[0] for group in groups], f"{tag}: canonical evidence disagreement")
        require(bool(groups) == row["answerable"], f"{tag}: only fully answerable queries have substantive required groups")
        require(not set(row["supporting_only_ids"]) & {cid for group in groups for cid in group}, f"{tag}: supporting-only ID marked sufficient")
        identity = (" ".join(row["query"].casefold().split()), " ".join(row["context"].casefold().split()))
        require(identity not in unique_queries, f"{tag}: duplicate query/context")
        unique_queries.add(identity)
        splits[row["group_id"]].add(row["split"])
        covered.update(all_ids)
        substantive.update(cid for group in groups for cid in group)
    require(all(len(value) == 1 for value in splits.values()), "Paraphrase group leakage")
    require(covered == semantic, f"Semantic chunks without coverage: {semantic - covered}")
    require(Counter(row["split"] for row in rows) == {"tune": 117, "heldout": 63}, "Unexpected split sizes")
    return {
        "total_queries": len(rows),
        "groups": len(splits),
        "splits": dict(Counter(row["split"] for row in rows)),
        "categories": dict(Counter(row["category"] for row in rows)),
        "sufficiency": dict(Counter(row["sufficiency"] for row in rows)),
        "by_split": {split: {
            "answerable": sum(row["answerable"] for row in rows if row["split"] == split),
            "sufficiency": dict(Counter(row["sufficiency"] for row in rows if row["split"] == split)),
        } for split in ("tune", "heldout")},
        "semantic_chunks": len(semantic),
        "relevance_coverage": len(covered),
        "substantive_evidence_coverage": len(substantive),
        "supporting_only_coverage_ids": sorted(covered - substantive),
        "explicit_only_excluded_ids": sorted(set(chunks) - semantic),
        "group_leakage": False,
        "label_status": LABEL_STATUS,
    }


def build() -> dict[str, bytes]:
    chunk_rows = read_jsonl(SOURCE / "rag_chunks.jsonl")
    chunks = {row["id"]: row for row in chunk_rows}
    require(len(chunks) == len(chunk_rows), "Duplicate source chunk IDs")
    controls = read_jsonl(SOURCE / "evaluation_cases.jsonl")
    labels = read_tsv(EVALS / "controls.tsv")
    authored = read_tsv(EVALS / "authored.tsv")
    mapping = {row["case_id"]: row for row in labels}
    require(len(mapping) == len(labels) == len(controls), "Control mapping count mismatch")
    require(set(mapping) == {row["case_id"] for row in controls}, "Missing/extra control mapping")
    rows = []
    exclusions = []
    for case in controls:
        cid = case["case_id"]
        label = mapping[cid]
        turns = case["turns"]
        require(turns[-1]["role"] == "user", f"{cid}: expected final user turn")
        prior = [f"{turn['role']}: {turn['content']}" for turn in turns[:-1]]
        # Only known conversational facts enter retrieval context. Fixtures are
        # evaluation-side state; exposing them would leak the desired answer.
        state = case["initial_state"]
        known = {key: state[key] for key in ("known_facts", "recommendation") if key in state}
        if known:
            prior.append("Ранее сообщённые условия: " + json.dumps(known, ensure_ascii=False))
        origin = {
            "kind": "adapted_source_control", "source_case_id": cid,
            "source_file": "edpalm_rag_v1/edpalm_rag_v1/evaluation_cases.jsonl",
            "source_execution_status": case["execution_status"],
            "label_method": "manual_source_reading_no_retrieval_feedback",
        }
        record = make_record(label, f"EV-{cid}", turns[-1]["content"], "\n".join(prior), origin)
        rows.append(record)
        if record["sufficiency"] in {"event_only", "policy_only"}:
            exclusions.append({"query_id": record["id"], "source_case_id": cid,
                               "scope": record["sufficiency"], "reason": record["label_reason"],
                               "excluded_from": ["answerable_retrieval_recall", "factual_abstention_accuracy"]})
    for number, label in enumerate(authored, start=1):
        record = make_record(label, f"EV-S{number:03d}", label["query"], label["context"], {
            "kind": "authored_synthetic", "anchor": label["anchor"],
            "source_file": "evals/authored.tsv", "label_method": "manual_source_reading_no_retrieval_feedback",
        })
        rows.append(record)
        if record["sufficiency"] in {"event_only", "policy_only"}:
            exclusions.append({"query_id": record["id"], "anchor": label["anchor"],
                               "scope": record["sufficiency"], "reason": record["label_reason"],
                               "excluded_from": ["answerable_retrieval_recall", "factual_abstention_accuracy"]})
    assign_splits(rows)
    report = validate(rows, chunks, controls, authored)
    queries = jsonl_bytes(rows)
    inputs = [SOURCE / "rag_chunks.jsonl", SOURCE / "evaluation_cases.jsonl",
              SOURCE / "evaluation_criteria.md", EVALS / "controls.tsv", EVALS / "authored.tsv",
              Path(__file__).resolve()]
    manifest = {
        "version": VERSION,
        "freeze_policy": "Freeze before benchmarking; any label/input change requires a new evaluation version and invalidates comparisons.",
        "label_status": LABEL_STATUS,
        "label_author": "AI coding agent, manually composed source-grounded synthetic labels; no human adjudication yet",
        "split_algorithm": "SHA256 version:group ordering; deterministic first-reachable whole-group subset sum to 63 heldout rows",
        "input_sha256": {str(path.relative_to(ROOT)).replace('\\', '/'): digest(path.read_bytes()) for path in inputs},
        "queries_sha256": digest(queries),
        "queries_path": f"evals/{QUERIES_FILENAME}",
        "split_group_sha256": digest(json_bytes(sorted((row["id"], row["group_id"], row["split"]) for row in rows))),
        "split_sha256": {split: digest(jsonl_bytes([row for row in rows if row["split"] == split])) for split in ("tune", "heldout")},
        "representation_C_access": "forbidden: all eval inputs, queries, labels, groups, and benchmark results",
        "counts": report,
    }
    return {QUERIES_FILENAME: queries, "manifest.json": json_bytes(manifest),
            "validation.json": json_bytes(report), "exclusions.jsonl": jsonl_bytes(exclusions)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate and byte-compare frozen artifacts without writing")
    args = parser.parse_args()
    artifacts = build()
    for name, content in artifacts.items():
        path = EVALS / name
        if args.check:
            require(path.exists() and path.read_bytes() == content, f"Frozen artifact differs: {path}")
        else:
            path.write_bytes(content)
    report = json.loads(artifacts["validation.json"])
    print(json.dumps({"status": "validated" if args.check else "prepared", **report}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
