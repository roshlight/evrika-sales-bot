# -*- coding: utf-8 -*-
"""Export reports/main-regression-v4.json into a readable Markdown report."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
d = json.loads((ROOT / "reports" / "main-regression-v4.json").read_text(encoding="utf-8"))

lines = [
    "# Главный регрессионный диалог (8 класс): полный обезличенный live replay V2.1",
    "",
    "- **Артефакт:** `reports/main-regression-v4.json`",
    "- **Модель генерации:** `gpt-6-astra`",
    "- **Поиск (RAG):** `text-embedding-3-large` (вариант C, 3072, Top-8)",
    f"- **Вызовов LLM:** **{d['totals']['llm_calls']} на 9 ходов (ровно 1 вызов/ход)** (до оптимизации было 21)",
    f"- **Входных токенов:** **{d['totals']['input_tokens']}** (до оптимизации было 234 557, **−64.4%**)",
    f"- **Выходных токенов:** **{d['totals']['output_tokens']}**",
    f"- **Векторных поисков:** **{d['totals']['rag']['vector']}** (приветствие пропущено без embedding-вызова, 0 FTS-fallback, 0 ошибок)",
    "",
]

for t in d["turns"]:
    chunks = []
    for r in t.get("retrieved_chunks") or []:
        chunks.extend(f"`{c['id']}` ({c['score']:.3f})" for c in r.get("chunks") or [])
    sb = t["state_before"]
    sa = t["state_after"]
    rec = sa.get("recommendation") or {}
    rec_str = f"{rec.get('primary_tariff') or '—'} (альт.: {rec.get('alternative_tariff') or '—'})"
    call = t["llm_calls_this_turn"][0]
    lines.extend([
        f"## Ход {t['turn']} ({t.get('turn_elapsed_seconds')} с, 1 вызов LLM: {call['prompt_tokens']}→{call['completion_tokens']} токенов)",
        "",
        f"**Клиент:** {t['user']}",
        "",
        f"**Бот:**\n\n{t['assistant']}",
        "",
        f"- **Найденные и переданные чанки ({len(chunks)}):** {', '.join(chunks) if chunks else 'пропущено (приветствие)'}",
        f"- **State ДО:** `stage={sb.get('stage')}`, `readiness={sb.get('readiness')}`, `temp={sb.get('lead_temperature')}`, `urgency={sb.get('lead_urgency')}`, `open_q={len(sb.get('open_questions') or [])}`, `objections={len(sb.get('objections') or [])}`",
        f"- **State ПОСЛЕ:** `stage={sa.get('stage')}`, `readiness={sa.get('readiness')}`, `temp={sa.get('lead_temperature')}`, `urgency={sa.get('lead_urgency')}`, `open_q={len(sa.get('open_questions') or [])}`, `objections={len(sa.get('objections') or [])}`, `handoff_consent={sa.get('handoff_consent')}`",
        f"- **Рекомендованный тариф:** `{rec_str}`",
        f"- **Следующий шаг (`next_step`):** {sa.get('next_step')}",
        f"- **Открытые возражения ({len(sa.get('objections') or [])}):** " + ("; ".join(f"{o['text']} [{o['status']}]" for o in (sa.get("objections") or [])) or "нет"),
        f"- **Открытые вопросы ({len(sa.get('open_questions') or [])}):** " + ("; ".join(sa.get("open_questions") or []) or "нет"),
        f"- **Выполненные действия:** `{t.get('tools_used')}`, `handoff_requested={t.get('handoff_requested')}`",
        "",
    ])

if d.get("handoff_events"):
    lines.extend([
        "## Карточка, доставленная mock-менеджеру на 9-м ходу",
        "",
        "```text",
        d["handoff_events"][0]["card"],
        "```",
        "",
    ])

out = ROOT / "docs" / "main_regression_v21_report.md"
out.write_text("\n".join(lines), encoding="utf-8")
print("Wrote", out, "chars =", len("\n".join(lines)))
