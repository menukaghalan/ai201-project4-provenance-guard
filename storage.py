import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


LOG_PATH = Path("audit_log.json")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_log() -> list[dict[str, Any]]:
    if not LOG_PATH.exists():
        return []

    try:
        with LOG_PATH.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (json.JSONDecodeError, OSError):
        return []

    if isinstance(data, list):
        return data
    return []


def save_log(entries: list[dict[str, Any]]) -> None:
    with LOG_PATH.open("w", encoding="utf-8") as file:
        json.dump(entries, file, indent=2)


def add_audit_entry(entry: dict[str, Any]) -> dict[str, Any]:
    entries = load_log()
    entry_with_time = {"timestamp": utc_now(), **entry}
    entries.append(entry_with_time)
    save_log(entries)
    return entry_with_time


def get_recent_entries(limit: int = 25) -> list[dict[str, Any]]:
    entries = load_log()
    return entries[-limit:]


def find_latest_classification(content_id: str) -> dict[str, Any] | None:
    for entry in reversed(load_log()):
        if entry.get("content_id") == content_id and entry.get("event_type") == "classification":
            return entry
    return None


def update_content_status(content_id: str, status: str, appeal_reasoning: str) -> bool:
    entries = load_log()
    found = False

    for entry in entries:
        if entry.get("content_id") == content_id and entry.get("event_type") == "classification":
            entry["status"] = status
            entry["appeal_reasoning"] = appeal_reasoning
            found = True

    if found:
        save_log(entries)

    return found
