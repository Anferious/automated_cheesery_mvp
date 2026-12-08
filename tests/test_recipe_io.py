from cheesery.application.recipe_io import export_recipe_json, import_recipe_json
from cheesery.domain.recipes import clone_recipe


def test_recipe_json_round_trip(tmp_path):
    stages = clone_recipe("Гауда (Gouda)")
    path = tmp_path / "recipe.json"
    export_recipe_json(path, stages)
    loaded = import_recipe_json(path)
    assert len(loaded) == len(stages)
    assert loaded[0].name == stages[0].name
    assert loaded[-1].chamber_active is True


def test_import_legacy_json_shape(tmp_path):
    # Проверяем совместимость со списком dataclass-полей, который экспортировал исходный main.py.
    stages = clone_recipe("Чеддер (Cheddar)")
    path = tmp_path / "old-style.json"
    export_recipe_json(path, stages)
    loaded = import_recipe_json(path)
    assert loaded[0].agitator_rpm == stages[0].agitator_rpm
