"""Dataset rows carry a schema version and a stable id, and older files still load (docs/ROW_SCHEMA.md; no kernel)."""
import json
import re
from pathlib import Path

from spacetope.brief import load
from spacetope.circulation import prepare
from spacetope.learn.dataset import ROW_SCHEMA, placement_row, read_rows, row_id, write_rows
from spacetope.solve.registry import GENERATORS

ROOT = Path(__file__).resolve().parent.parent


def rows(name="three_rooms", seed=0):
    brief = prepare(load(ROOT / "fixtures" / f"{name}.yaml"))[0]
    return [placement_row(brief, pl, "beam", seed) for pl in GENERATORS["beam"](brief, None, seed)]


def test_every_row_has_a_version_and_an_id():
    for r in rows():
        assert r["row_schema"] == ROW_SCHEMA and re.fullmatch(r"[0-9a-f]{16}", r["row_id"])


def test_the_id_names_the_brief_and_its_contacts_only():
    rs = rows()
    assert len({r["row_id"] for r in rs}) == len({json.dumps(r["signature"]) for r in rs}) > 1
    r = rs[0]
    assert row_id(r["brief"], r["signature"]) == r["row_id"]
    other = {**r["brief"], "name": "another"}
    assert row_id(other, r["signature"]) != r["row_id"]
    assert row_id(dict(reversed(list(r["brief"].items()))), r["signature"]) == r["row_id"]  # key order does not matter


def test_the_id_survives_the_file(tmp_path):
    rs = rows("eight_rooms_corridor")
    write_rows(rs, tmp_path / "rows.jsonl")
    back = read_rows(tmp_path / "rows.jsonl")
    assert [r["row_id"] for r in back] == [r["row_id"] for r in rs]
    assert all(row_id(r["brief"], r["signature"]) == r["row_id"] for r in back)


def test_rows_from_before_the_schema_still_load(tmp_path):
    new = rows()
    old = [{k: v for k, v in r.items() if k not in ("row_schema", "row_id")} for r in new]
    write_rows(old, tmp_path / "old.jsonl")
    back = read_rows(tmp_path / "old.jsonl")
    assert [r["row_id"] for r in back] == [r["row_id"] for r in new] and {r["row_schema"] for r in back} == {0}


def test_a_stored_id_is_never_recomputed(tmp_path):
    r = {**rows()[0], "row_id": "0123456789abcdef"}
    write_rows([r], tmp_path / "rows.jsonl")
    assert read_rows(tmp_path / "rows.jsonl")[0]["row_id"] == "0123456789abcdef"
