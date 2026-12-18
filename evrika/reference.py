"""Local retrieval of EdPalm consultation notes imported from Roberta."""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path


_CORPUS = Path(__file__).with_name("reference_notes.jsonl")
_STOP_WORDS = {
    "больше", "вашего", "вашему", "какой", "какие", "когда", "может", "можно",
    "нашем", "нужно", "пожалуйста", "подскажите", "получить", "просто", "расскажите",
    "сейчас", "скажите", "такое", "такой", "хочу", "чтобы", "этого",
}


def _normalize(text: str) -> str:
    return text.casefold().replace("ё", "е")


@lru_cache(maxsize=1)
def _notes() -> dict[str, dict]:
    with _CORPUS.open(encoding="utf-8") as source:
        rows = [json.loads(line) for line in source if line.strip()]
    return {row["id"]: row for row in rows}


def find_reference_notes(question: str, limit: int = 3) -> list[dict]:
    words = dict.fromkeys(re.findall(r"[a-zа-я]{4,}", _normalize(question)))
    terms = [word[:-2] if len(word) >= 7 else word for word in words if word not in _STOP_WORDS]
    query = " OR ".join(f'"{term}"*' for term in dict.fromkeys(terms[:24]))
    if not query:
        return []

    notes = _notes()
    with closing(sqlite3.connect(":memory:")) as index:
        index.execute(
            "CREATE VIRTUAL TABLE notes USING fts5(id UNINDEXED, title, tags, situation, note)"
        )
        index.executemany(
            "INSERT INTO notes VALUES (?, ?, ?, ?, ?)",
            (
                (key, _normalize(row["title"]), _normalize(" ".join(row["tags"])),
                 _normalize(row["situation"]), _normalize(row["notes"]))
                for key, row in notes.items()
            ),
        )
        matches = index.execute(
            "SELECT id FROM notes WHERE notes MATCH ? "
            "ORDER BY bm25(notes, 0, 5, 3, 2, 1), id LIMIT ?",
            (query, limit),
        ).fetchall()
    return [
        {key: value for key, value in notes[record_id].items() if key not in {"tags", "situation"}}
        for (record_id,) in matches
    ]
