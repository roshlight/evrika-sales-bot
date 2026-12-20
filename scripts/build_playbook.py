"""Build consultation guidance from supplied tables; never a product catalog."""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "SOURCE_MATERIALS" / "consultation_scripts"
TOPICS = SOURCE / "topics_T01_T27.txt"
DETAILS = SOURCE / "detailed_scenarios.md"
OUT = ROOT / "knowledge" / "consultation_playbook.jsonl"

def plain(s):
    s = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", s)
    return s.replace("**", "").strip()

def refs(s):
    return sorted(set(re.findall(r"\bP\d{4}\b", s)))

def meta(path, line, topic_id, topic, kind, raw):
    return dict(kind=kind, topic_id=topic_id, topic=topic,
                source_file=path.relative_to(ROOT).as_posix(), source_line=line,
                source_refs=refs(raw), current_product_terms_verified=False,
                use="consultation_guidance_only")

def main():
    broad, details, mapping = [], [], {}
    with TOPICS.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter="\t")
        next(reader)
        last = reader.line_num
        for row in reader:
            start, last = last + 1, reader.line_num
            if not row or not row[0].strip():
                continue
            if len(row) != 6:
                raise ValueError(f"Unexpected TSV columns at {start}: {len(row)}")
            label, stage, new, renewal, scripts, calls = row
            topic_id, topic = (x.strip() for x in label.split("·", 1))
            mapping[topic] = topic_id
            broad.append(dict(meta(TOPICS, start, topic_id, topic, "overview", calls),
                              id=f"{topic_id}-O{len(broad)%4+1:02d}", stage=stage,
                              new_customer=new, renewal=renewal, script_reference=scripts))
    per_topic = {}
    for i, line in enumerate(DETAILS.read_text(encoding="utf-8-sig").splitlines(), 1):
        if i <= 2 or not line.strip():
            continue
        cols = [plain(x) for x in line.strip().strip("|").split("|")]
        if len(cols) != 5:
            raise ValueError(f"Unexpected Markdown columns at {i}: {len(cols)}")
        topic, applies, sample, action, limitations = cols
        topic_id = mapping[topic]
        per_topic[topic_id] = per_topic.get(topic_id, 0) + 1
        details.append(dict(meta(DETAILS, i, topic_id, topic, "detailed_scenario", limitations),
                            id=f"{topic_id}-D{per_topic[topic_id]:02d}", applicability=applies,
                            sample_reply=sample, next_action=action, limitations=limitations))
    assert len(mapping) == 27 and len(broad) == 108 and len(details) == 208, (len(mapping),len(broad),len(details))
    assert "T03" not in per_topic and all(n == 8 for n in per_topic.values())
    rows = details + broad
    assert len({r["id"] for r in rows}) == len(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"Wrote {len(details)} detailed + {len(broad)} overview records; {len(mapping)} topics: {OUT}")

if __name__ == "__main__":
    main()
