import asyncio
import hashlib
from pathlib import Path
from typing import Any

import yaml

from app.config.settings import get_settings


class PolicyStore:
    def __init__(self, config_path: str | None = None) -> None:
        settings = get_settings()
        self._config_path = Path(config_path or settings.RULES_CONFIG_PATH)
        self._lock = asyncio.Lock()
        self.config: dict[str, Any] = {}
        self.version_hash: str = ""
        self._load()

    def _resolve_path(self) -> Path:
        if self._config_path.is_absolute() and self._config_path.exists():
            return self._config_path
        candidates = [
            self._config_path,
            Path.cwd() / self._config_path,
            Path(__file__).resolve().parents[3] / self._config_path,
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return self._config_path

    def _load(self) -> None:
        path = self._resolve_path()
        raw = path.read_bytes()
        self.version_hash = hashlib.sha256(raw).hexdigest()
        self.config = yaml.safe_load(raw) or {}

    async def reload(self) -> None:
        async with self._lock:
            self._load()

    def rate_limits(self) -> list[dict[str, Any]]:
        return self.config.get("rate_limits", []) or []

    def allowed_tools(self) -> list[str]:
        return (self.config.get("tools", {}) or {}).get("allowed", []) or []

    def blocked_tools(self) -> list[str]:
        return (self.config.get("tools", {}) or {}).get("blocked", []) or []

    def parameter_rules(self) -> dict[str, Any]:
        return self.config.get("parameter_rules", {}) or {}

    def sequence_rules(self) -> list[dict[str, Any]]:
        return self.config.get("sequence_rules", []) or []

    def department_restrictions(self) -> dict[str, Any]:
        return (self.config.get("permission_rules", {}) or {}).get("department_restrictions", {}) or {}

    def data_scope_rules(self) -> dict[str, Any]:
        return self.config.get("data_scope_rules", {}) or {}

    def action_risk_scores(self) -> dict[str, Any]:
        return self.config.get("action_risk_scores", {}) or {}

    def risk_categories(self) -> dict[str, Any]:
        return self.config.get("risk_categories", {}) or {}

    def decision_thresholds(self) -> dict[str, Any]:
        return self.config.get("decision_thresholds", {}) or {}


_policy_store: PolicyStore | None = None


def get_policy_store() -> PolicyStore:
    global _policy_store
    if _policy_store is None:
        _policy_store = PolicyStore()
    return _policy_store
