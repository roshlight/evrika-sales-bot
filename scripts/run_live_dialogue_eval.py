"""Run the supplied synthetic dialogue controls against the configured live LLM.

No Telegram transport or real handoff is invoked. Results are written to the
explicit output path and contain only synthetic evaluation content.
"""
import argparse
import asyncio
import json
import logging
import os
import time
from pathlib import Path

from app.agent.runtime import AgentRuntime
from app.config import Config
from app.knowledge.rag_v2 import RagV2
from app.llm.llm_client import LLMClient
from app.storage.sqlite_store import SQLiteStore

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "EdPalm_RAG_Lab/EdPalm_RAG_Lab/edpalm_rag_v1/edpalm_rag_v1/evaluation_cases.jsonl"


async def run_case(case, config, logger):
    store = SQLiteStore(":memory:")
    llm = LLMClient(config)
    rag = RagV2()
    runtime = AgentRuntime(store, llm, rag, config=config)
    chat_id = 900000000 + int(''.join(ch for ch in case['case_id'] if ch.isdigit()))
    state = case.get("initial_state", {})
    facts = state.get("known_facts", {})
    if facts:
        updates = {k: v for k, v in facts.items() if isinstance(v, str)}
        if updates:
            store.update_context(chat_id, qualification_updates=updates)
        if facts.get("country"):
            store.update_context(chat_id, country=facts["country"])
    answers = []
    started = time.monotonic()
    start_calls = llm.metrics["calls"]
    start_input = llm.metrics["input_tokens"]
    start_output = llm.metrics["output_tokens"]
    start_retrieval = dict(rag.metrics)
    try:
        for index, turn in enumerate(case["turns"], 1):
            if turn.get("role") != "user":
                continue
            with store.db:
                store.db.execute(
                    "INSERT INTO conversation_turns(chat_id,role,content,revision,delivery_status,batch_message_ids,created_at) VALUES (?,?,?,?,?,?,?)",
                    (chat_id, "user", turn["content"], index, "sent", "[]", "2026-11-29T00:00:00+00:00"),
                )
            batch = [{"message_id": index, "raw_text": turn["content"]}]
            result = await runtime.generate(chat_id, batch, index, lambda: True)
            answers.append({"user": turn["content"], "assistant": result.content,
                            "handoff_requested": bool(result.handoffs),
                            "staged_updates": result.updates})
            with store.db:
                store.db.execute(
                    "INSERT INTO conversation_turns(chat_id,role,content,revision,delivery_status,batch_message_ids,created_at) VALUES (?,?,?,?,?,?,?)",
                    (chat_id, "assistant", result.content, index, "sent", "[]", "2026-11-29T00:00:01+00:00"),
                )
        return {"case_id": case["case_id"], "model": config.model,
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "status": "completed",
                "llm_calls": llm.metrics["calls"] - start_calls,
                "input_tokens": llm.metrics["input_tokens"] - start_input,
                "output_tokens": llm.metrics["output_tokens"] - start_output,
                "retrieval": {key: value - start_retrieval.get(key, 0) for key, value in rag.metrics.items()},
                "turns": answers, "required_behaviour": case.get("required_behaviour", []),
                "forbidden_claims": case.get("forbidden_claims", []),
                "critical_fail_if_violated": case.get("critical_fail_if_violated", False)}
    except Exception as exc:
        logger.exception("case failed case_id=%s exception=%s", case["case_id"], type(exc).__name__)
        return {"case_id": case["case_id"], "model": config.model,
                "elapsed_seconds": round(time.monotonic() - started, 3), "status": "error",
                "error_type": type(exc).__name__,
                "llm_calls": llm.metrics["calls"] - start_calls,
                "input_tokens": llm.metrics["input_tokens"] - start_input,
                "output_tokens": llm.metrics["output_tokens"] - start_output,
                "retrieval": {key: value - start_retrieval.get(key, 0) for key, value in rag.metrics.items()},
                "turns": answers}
    finally:
        await llm.close()
        store.close()


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=69)
    parser.add_argument("--output", type=Path, default=ROOT / "reports/live-dialogue-eval.json")
    parser.add_argument("--timeout", type=float, default=None,
                        help="Per-request LLM timeout in seconds (default: configured value)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    config = Config.from_env()
    if args.timeout is not None:
        config.llm_timeout_seconds = args.timeout
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()][:args.limit]
    results = []

    def summarize(rows):
        completed = [row for row in rows if row["status"] == "completed"]
        elapsed = sorted(row["elapsed_seconds"] for row in completed)
        def percentile(p):
            if not elapsed:
                return None
            return elapsed[min(len(elapsed) - 1, max(0, int((len(elapsed) - 1) * p + 0.5)))]
        return {
            "llm_calls": sum(row.get("llm_calls", 0) for row in rows),
            "input_tokens": sum(row.get("input_tokens", 0) for row in rows),
            "output_tokens": sum(row.get("output_tokens", 0) for row in rows),
            "case_elapsed_p50_seconds": percentile(0.50),
            "case_elapsed_p95_seconds": percentile(0.95),
            "retrieval": {key: sum(row.get("retrieval", {}).get(key, 0) for row in rows)
                          for key in ("search_calls", "vector", "fts", "fts_fallback", "errors")},
            "cost": "not calculated: provider pricing is unverified",
        }

    for i, case in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] {case['case_id']}", flush=True)
        results.append(await run_case(case, config, logging.getLogger("live_eval")))
        report = {"model": config.model, "cases_requested": len(cases),
                  "cases_completed": sum(r["status"] == "completed" for r in results),
                  "cases_errored": sum(r["status"] == "error" for r in results),
                  "summary": summarize(results),
                  "results": results}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, args.output)
    print(f"Wrote {len(results)} synthetic cases to {args.output}")


if __name__ == "__main__":
    asyncio.run(main())
