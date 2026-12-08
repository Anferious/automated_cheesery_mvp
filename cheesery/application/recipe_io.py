"""Импорт и экспорт технологических карт JSON."""
from __future__ import annotations
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any
from cheesery.domain.models import StageConfig
from cheesery.domain.recipes import validate_recipe


def export_recipe_json(path: str | Path, stages: list[StageConfig]) -> None:
    validate_recipe(stages)
    payload = [asdict(stage) for stage in stages]
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def import_recipe_json(path: str | Path) -> list[StageConfig]:
    payload: Any = json.loads(Path(path).read_text(encoding="utf-8"))
    # Совместимость с JSON-массивом, который экспортировал исходный main.py.
    if isinstance(payload, dict) and "stages" in payload:
        payload = payload["stages"]
    if not isinstance(payload, list):
        raise ValueError("Формат рецепта должен быть JSON-массивом этапов.")

    allowed = set(StageConfig.__dataclass_fields__.keys())
    result: list[StageConfig] = []
    for index, item in enumerate(payload, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Этап №{index}: ожидался JSON-объект.")
        unknown = set(item) - allowed
        if unknown:
            raise ValueError(f"Этап №{index}: неизвестные поля: {', '.join(sorted(unknown))}.")
        try:
            stage = StageConfig(**item)
            stage.validate()
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Некорректный этап №{index}: {exc}") from exc
        result.append(stage)
    validate_recipe(result)
    return result
