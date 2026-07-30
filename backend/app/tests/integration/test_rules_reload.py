import shutil

import pytest

from app.config.settings import get_settings
from app.rules.engine import policy_loader
from app.rules.engine.policy_loader import PolicyStore, get_policy_store


async def test_get_rules_endpoint_returns_200(async_client):
    resp = await async_client.get("/api/v1/rules")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


async def test_reload_endpoint_returns_version_hash(async_client):
    resp = await async_client.post("/api/v1/rules/reload")
    assert resp.status_code == 200
    body = resp.json()
    assert body["reloaded"] is True
    assert body["version_hash"]
    assert body["rule_count"] > 0


async def test_reload_picks_up_changed_rules_yaml(tmp_path, monkeypatch):
    real_settings = get_settings()
    original_path = real_settings.RULES_CONFIG_PATH

    temp_config = tmp_path / "rules.yaml"
    shutil.copyfile(original_path, temp_config)

    # Point a fresh PolicyStore at the temp copy and confirm its version_hash
    # changes after we mutate the file and call reload().
    store = PolicyStore(config_path=str(temp_config))
    original_hash = store.version_hash

    content = temp_config.read_text(encoding="utf-8")
    mutated = content + "\n# mutated-for-test\n"
    temp_config.write_text(mutated, encoding="utf-8")

    await store.reload()
    assert store.version_hash != original_hash


async def test_reload_via_global_policy_store_singleton(tmp_path, monkeypatch):
    real_settings = get_settings()
    original_path = real_settings.RULES_CONFIG_PATH

    temp_config = tmp_path / "rules.yaml"
    shutil.copyfile(original_path, temp_config)

    monkeypatch.setattr(real_settings, "RULES_CONFIG_PATH", str(temp_config))
    monkeypatch.setattr(policy_loader, "_policy_store", None)

    store = get_policy_store()
    original_hash = store.version_hash

    content = temp_config.read_text(encoding="utf-8")
    temp_config.write_text(content + "\n# mutated-again\n", encoding="utf-8")

    await store.reload()
    assert get_policy_store().version_hash != original_hash

    # cleanup: reset the global singleton so later tests get the real config back
    monkeypatch.setattr(policy_loader, "_policy_store", None)
