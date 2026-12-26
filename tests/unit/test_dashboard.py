"""The Power BI project is generated: its fields exist and its versioned copy is current."""

import json
import re
from pathlib import Path

import pytest

from bankguard.dashboard import model, report
from bankguard.dashboard.export import SOURCE, project_files

REPOSITORY = Path(__file__).resolve().parents[2]
COLUMNS = {(table.name, column.name) for table in model.TABLES for column in table.columns}
NAMES = {measure.name for measure in model.MEASURES}


def test_the_versioned_project_is_the_generated_one() -> None:
    expected = project_files()
    folder = REPOSITORY / SOURCE
    versioned = {
        path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8")
        for path in folder.rglob("*")
        if path.is_file() and path.name != "README.md" and ".pbi/" not in path.as_posix()
    }

    assert versioned == expected
    assert (REPOSITORY / "docs" / "kpi_dictionary.md").read_text(
        encoding="utf-8"
    ) == model.dictionary()


@pytest.mark.parametrize("measure", model.MEASURES, ids=lambda measure: measure.name)
def test_measures_only_use_fields_that_exist(measure: model.Measure) -> None:
    text = re.sub(r'"[^"]*"', "", measure.expression)
    for table, column in re.findall(r"(\w+)\[([^\]]+)\]", text):
        assert (table, column) in COLUMNS
    for name in re.findall(r"(?<!\w)\[([^\]]+)\]", text):
        assert name in NAMES


def test_relationships_and_orders_use_columns_that_exist() -> None:
    for many, key, one, other in model.RELATIONSHIPS:
        assert {(many, key), (one, other)} <= COLUMNS
    for table in model.TABLES:
        for column in table.columns:
            assert not column.sort_by or (table.name, column.sort_by) in COLUMNS


def test_pages_have_unique_visuals_inside_the_page_without_overlaps() -> None:
    pages: dict[str, list[dict[str, float]]] = {}
    for path, text in report.files().items():
        if path.endswith("visual.json"):
            pages.setdefault(path.split("/")[2], []).append(json.loads(text)["position"])

    assert len(pages) == 4
    for boxes in pages.values():
        for index, box in enumerate(boxes):
            assert box["x"] >= 0
            assert box["x"] + box["width"] <= report.WIDTH
            assert box["y"] + box["height"] <= report.HEIGHT
            for other in boxes[index + 1 :]:
                apart = (
                    box["x"] + box["width"] <= other["x"]
                    or other["x"] + other["width"] <= box["x"]
                    or box["y"] + box["height"] <= other["y"]
                    or other["y"] + other["height"] <= box["y"]
                )
                assert apart


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(KeyError):
        report.visual("card", (0, 0, 1, 1), {"Values": ["Operaciones[No existe]"]})


def test_the_project_does_not_reveal_folders_or_credentials() -> None:
    text = "\n".join(project_files().values())

    assert "Users" not in text
    assert not re.search(r"password|postgres|localhost", text, re.IGNORECASE)
