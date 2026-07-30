from typing import Any

from app.rules.engine.policy_loader import PolicyStore

_ROW_COUNT_KEYS = ("row_count", "rows", "num_rows", "row_limit")
_RECORD_KEYS = ("records", "record_count", "num_records")
_FILE_SIZE_KEYS = ("file_size_bytes", "file_size", "size_bytes")
_BATCH_SIZE_KEYS = ("batch_size", "batch_count", "num_operations", "operations")


def _first_int(parameters: dict, keys: tuple[str, ...]) -> int | None:
    for key in keys:
        value = parameters.get(key)
        if value is None:
            continue
        if isinstance(value, list | tuple):
            return len(value)
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return None


class ScopeValidator:
    def __init__(self, policy_store: PolicyStore) -> None:
        self._policy_store = policy_store

    def check(self, parameters: dict) -> list[dict]:
        if not isinstance(parameters, dict):
            return []

        violations: list[dict] = []
        scope_rules = self._policy_store.data_scope_rules()

        checks: list[tuple[str, tuple[str, ...], str, str]] = [
            ("max_rows_per_query", _ROW_COUNT_KEYS, "row_count", "max_rows_per_query"),
            ("max_records_per_batch", _RECORD_KEYS, "records", "max_records_per_batch"),
            ("max_file_size_bytes", _FILE_SIZE_KEYS, "file_size_bytes", "max_file_size_bytes"),
            ("max_batch_operations", _BATCH_SIZE_KEYS, "batch_size", "max_batch_operations"),
        ]

        for limit_key, param_keys, field_label, rule_name in checks:
            limit = scope_rules.get(limit_key)
            if limit is None:
                continue
            actual = _first_int(parameters, param_keys)
            if actual is not None and actual > limit:
                violations.append(
                    {
                        "rule_type": "data_scope",
                        "severity": "medium",
                        "risk_weight": scope_rules.get("risk_weight", 20),
                        "field": field_label,
                        "matched": f"{actual} > {limit}",
                        "rule_name": rule_name,
                    }
                )

        return violations
