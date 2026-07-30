import re
from typing import Any

from app.rules.engine.policy_loader import PolicyStore

_MATCH_SNIPPET_MAX_LEN = 200


def _stringify(parameters: Any, prefix: str = "") -> list[tuple[str, str]]:
    fields: list[tuple[str, str]] = []
    if isinstance(parameters, dict):
        for key, value in parameters.items():
            field = f"{prefix}.{key}" if prefix else str(key)
            fields.extend(_stringify(value, field))
    elif isinstance(parameters, list | tuple):
        for index, value in enumerate(parameters):
            field = f"{prefix}[{index}]"
            fields.extend(_stringify(value, field))
    elif parameters is None:
        pass
    else:
        fields.append((prefix or "value", str(parameters)))
    return fields


def _truncate(text: str) -> str:
    if len(text) <= _MATCH_SNIPPET_MAX_LEN:
        return text
    return text[:_MATCH_SNIPPET_MAX_LEN] + "..."


class InjectionValidator:
    def __init__(self, policy_store: PolicyStore) -> None:
        self._policy_store = policy_store

    def scan(self, parameters: dict) -> list[dict]:
        violations: list[dict] = []
        rules = self._policy_store.parameter_rules()
        fields = _stringify(parameters)
        total_bytes = sum(len(value.encode("utf-8", errors="ignore")) for _, value in fields)

        for rule_name, rule_cfg in rules.items():
            if not rule_cfg or not rule_cfg.get("enabled", False):
                continue

            if rule_name == "large_payload":
                max_bytes = rule_cfg.get("max_bytes")
                if max_bytes is not None and total_bytes > max_bytes:
                    violations.append(
                        {
                            "rule_type": rule_name,
                            "severity": rule_cfg.get("severity", "medium"),
                            "risk_weight": rule_cfg.get("risk_weight", 0),
                            "field": "__payload__",
                            "matched": f"{total_bytes} bytes",
                            "rule_name": rule_name,
                        }
                    )
                continue

            patterns = rule_cfg.get("patterns")
            keywords = rule_cfg.get("keywords")

            for field, value in fields:
                if patterns:
                    for pattern in patterns:
                        match = re.search(pattern, value)
                        if match:
                            violations.append(
                                {
                                    "rule_type": rule_name,
                                    "severity": rule_cfg.get("severity", "medium"),
                                    "risk_weight": rule_cfg.get("risk_weight", 0),
                                    "field": field,
                                    "matched": _truncate(match.group(0)),
                                    "rule_name": rule_name,
                                }
                            )
                if keywords:
                    upper_value = value.upper()
                    for keyword in keywords:
                        if keyword.upper() in upper_value:
                            violations.append(
                                {
                                    "rule_type": rule_name,
                                    "severity": rule_cfg.get("severity", "medium"),
                                    "risk_weight": rule_cfg.get("risk_weight", 0),
                                    "field": field,
                                    "matched": _truncate(keyword),
                                    "rule_name": rule_name,
                                }
                            )

        return violations
