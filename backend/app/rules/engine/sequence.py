import uuid

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.runtime_state import SequenceState
from app.rules.engine.policy_loader import PolicyStore

_CACHE_TTL_SECONDS = 3600


class SequenceEngine:
    def __init__(self, policy_store: PolicyStore) -> None:
        self._policy_store = policy_store

    def _find_sequence(self, sequence_name: str) -> dict | None:
        for entry in self._policy_store.sequence_rules():
            if entry.get("name") == sequence_name:
                return entry
        return None

    @staticmethod
    def _cache_key(session_id: str, sequence_name: str) -> str:
        return f"seq:{session_id}:{sequence_name}"

    async def check_step(
        self,
        db: AsyncSession,
        redis: Redis,
        session_id: str,
        sequence_name: str,
        step: str,
    ) -> tuple[bool, str | None]:
        sequence_cfg = self._find_sequence(sequence_name)
        if sequence_cfg is None:
            return True, None

        steps: list[str] = sequence_cfg.get("steps", []) or []
        if step not in steps:
            return True, None

        enforce_order = sequence_cfg.get("enforce_order", False)

        try:
            session_uuid = uuid.UUID(str(session_id))
        except (ValueError, TypeError):
            session_uuid = None

        state: SequenceState | None = None
        if session_uuid is not None:
            result = await db.execute(
                select(SequenceState).where(
                    SequenceState.session_id == session_uuid,
                    SequenceState.sequence_name == sequence_name,
                )
            )
            state = result.scalar_one_or_none()

        cache_key = self._cache_key(str(session_id), sequence_name)
        cached_step = await redis.get(cache_key)

        completed_steps: list[str] = list(state.completed_steps) if state else []
        current_step: str | None = cached_step or (state.current_step if state else None)

        if enforce_order:
            if current_step is None:
                expected_index = 0
            else:
                if current_step not in steps:
                    expected_index = 0
                else:
                    expected_index = steps.index(current_step) + 1

            expected_step = steps[expected_index] if expected_index < len(steps) else None

            if step != expected_step:
                reason = (
                    f"Sequence '{sequence_name}' expected step "
                    f"'{expected_step}' but received '{step}'"
                )
                if sequence_cfg.get("reject_on_violation", True):
                    return False, reason
                return True, reason

        if step not in completed_steps:
            completed_steps.append(step)
        is_complete = completed_steps == steps or (
            len(completed_steps) >= len(steps) and set(steps).issubset(set(completed_steps))
        )

        if session_uuid is not None:
            if state is None:
                state = SequenceState(
                    session_id=session_uuid,
                    sequence_name=sequence_name,
                    current_step=step,
                    completed_steps=completed_steps,
                    is_complete=is_complete,
                )
                db.add(state)
            else:
                state.current_step = step
                state.completed_steps = completed_steps
                state.is_complete = is_complete
            await db.flush()

        await redis.set(cache_key, step, ex=_CACHE_TTL_SECONDS)

        return True, None
