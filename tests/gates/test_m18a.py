"""M18a gate: the contract with programs that read spacetope's output (STATUS §2.4, docs/CONTRACT.md).

Lines here: the schemas validate the golden outputs of four fixtures, and fresh runs still produce them; every error
kind comes from a brief made to cause it, with its own exit code; `--version` prints both versions; `--options`;
`--deterministic` gives identical options on two runs, also when both run at once. The Linux job and the release tag
are the gate's other two lines and cannot be checked from a test.

`python -m tests.gates.test_m18a` writes the goldens again, for a change that is meant.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import jsonschema   # installed with topologicpy (through nbformat)
import pytest

import spacetope
from spacetope.contract import CONTRACT, EXIT_CODES, SCHEMAS, schema

pytestmark = pytest.mark.gate_m18a
ROOT = Path(__file__).resolve().parent.parent.parent
GOLDEN = ROOT / "tests" / "golden" / "contract_1"
GOLDENS = {"three_rooms": "beam", "eight_rooms_corridor": "beam", "two_levels_stair": "beam", "house_ground": "cpsat"}
FILES = {"options.json": "options", "option_00.brief.json": "brief", "option_00.placement.json": "placement",
         "option_00.doors.json": "doors"}


def cli(*args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "spacetope.cli", *map(str, args)], cwd=ROOT, capture_output=True, text=True)


def golden_args(name: str, out) -> list:
    extra = ["--deterministic", "--params", '{"k": 2, "time_limit": 10}'] if GOLDENS[name] == "cpsat" else []
    return ["generate", f"fixtures/{name}.yaml", "--generator", GOLDENS[name], "--options", 2, "--save", "--out", out, *extra]


def check(name: str, data) -> None:
    jsonschema.Draft202012Validator(schema(name)).validate(data)


def stable(name: str, data):
    """A file without what differs between machines and runs: timings, the kernel's version and where it was saved."""
    if name != "options.json":
        return data
    d = json.loads(re.sub(r" in \d+\.\d+s", "", json.dumps(data)))
    for k in ("t_gen", "t_realise", "kernel"):
        d.pop(k)
    for o in d["options"]:
        o["saved"] = {k: Path(v).name for k, v in o["saved"].items()}
    return d


# --- schemas and goldens -----------------------------------------------------------------------------------------
def test_schemas_are_valid_schemas():
    for name in SCHEMAS:
        jsonschema.Draft202012Validator.check_schema(schema(name))
    assert schema("options")["properties"]["contract"]["const"] == CONTRACT


def test_every_brief_in_the_repository_meets_the_schema():
    import yaml
    briefs = [p for d in ("", "site", "field", "volume", "tall", "growth") for p in (ROOT / "fixtures" / d).glob("*.yaml")]
    assert len(briefs) > 20
    for p in briefs:
        check("brief", yaml.safe_load(p.read_text()))


@pytest.mark.parametrize("name", GOLDENS)
def test_schemas_validate_the_goldens(name):
    found = [f for f in FILES if (GOLDEN / name / f).exists()]
    assert set(FILES) - set(found) <= {"option_00.doors.json"}      # only a brief with circulation has doors
    for f in found:
        check(FILES[f], json.loads((GOLDEN / name / f).read_text()))


def test_the_schema_reads_the_growth_keys():
    """Lanes meet here: `access: graph` (M30) is part of the brief's schema, so a wrong value is refused, not ignored."""
    import yaml
    good = yaml.safe_load((ROOT / "fixtures" / "growth" / "flat_hall.yaml").read_text())
    for spoil in (lambda d: d["circulation"].update(access="doors"), lambda d: d.update(grow="spiral"), lambda d: d.update(order_variants=9),
                  lambda d: d["circulation"].update(entry=[{"from": "exterior"}]), lambda d: d["spaces"][0].update(through="yes")):
        d = json.loads(json.dumps(good))
        spoil(d)
        with pytest.raises(jsonschema.ValidationError):
            check("brief", d)


def test_a_tall_room_with_door_graph_access_is_refused_plainly():
    """The beam cannot place a room over two levels (M43) and cpsat cannot take `access: graph` (M30): say both."""
    from spacetope.brief import Brief
    from spacetope.pipeline import generate_with_fallback
    from spacetope.solve.registry import GENERATORS, GeneratorUnsupported
    b = Brief.from_dict({"name": "tall_graph", "levels": 2, "level_height": 3, "circulation": {
        "access": "graph", "stairs": [{"name": "st", "w": 3, "l": 5}], "entry": [{"space": "hall"}]},
        "spaces": [{"name": "hall", "w": 6, "l": 6, "h": 3, "serves": [0, 1], "through": True},
                   {"name": "study", "w": 4, "l": 4, "h": 3, "wishes": {"level": 1}}],
        "contacts": [["hall", "st"], ["st", "study"]]})
    assert Brief.from_dict(b.to_dict()).to_dict() == b.to_dict()
    for name in ("beam", "cpsat"):
        with pytest.raises(GeneratorUnsupported):
            GENERATORS[name](b, None, 0)
    with pytest.raises(GeneratorUnsupported, match="several levels.*access: graph"):
        generate_with_fallback(b)


def test_schemas_refuse_what_breaks_the_contract():
    good = json.loads((GOLDEN / "three_rooms" / "options.json").read_text())
    for spoil in (lambda d: d.pop("contract"), lambda d: d.update(contract=2), lambda d: d["options"][0].pop("placement"),
                  lambda d: d["options"][0]["scores"].pop("daylight"), lambda d: d["options"][0].update(ok="yes")):
        d = json.loads(json.dumps(good))
        spoil(d)
        with pytest.raises(jsonschema.ValidationError):
            check("options", d)


@pytest.mark.slow
@pytest.mark.parametrize("name", GOLDENS)
def test_a_fresh_run_meets_the_contract(name, tmp_path):
    res = cli(*golden_args(name, tmp_path))
    assert res.returncode == 0, res.stderr[-500:]
    assert json.loads(res.stdout)["contract"] == CONTRACT
    for f, kind in FILES.items():
        assert (tmp_path / f).exists() == (GOLDEN / name / f).exists()
        if (tmp_path / f).exists():
            new = json.loads((tmp_path / f).read_text())
            check(kind, new)
            if GOLDENS[name] == "beam":
                assert stable(f, new) == stable(f, json.loads((GOLDEN / name / f).read_text())), f


# --- errors ------------------------------------------------------------------------------------------------------
TOO_SMALL = {"name": "tight", "level_height": 3, "envelope": {"w": 5, "l": 5, "h": 3},
             "spaces": [{"name": n, "w": 4, "l": 4, "h": 3} for n in ("a", "b")], "contacts": [["a", "b"]]}
NO_STAIR = {"name": "no_stair", "levels": 2, "level_height": 3, "circulation": {"corridor": {"w": 2, "l": 8}},
            "spaces": [{"name": "a", "w": 4, "l": 4, "h": 3}]}
CASES = [
    ("not_yaml", "name: [unclosed", [], "invalid_brief"),
    ("no_size", {"name": "x", "spaces": [{"name": "a", "l": 3, "h": 3}]}, [], "invalid_brief"),
    ("a_list", [1, 2], [], "invalid_brief"),
    ("not_a_number", {"name": "x", "spaces": [{"name": "a", "w": "wide", "l": 3, "h": 3}]}, [], "invalid_brief"),
    ("no_file", None, [], "invalid_brief"),
    ("no_stair", NO_STAIR, [], "invalid_brief"),
    ("two_levels_treemap", ROOT / "fixtures" / "two_levels_stair.yaml", ["--generator", "treemap"], "unsupported"),
    ("tight_cpsat", TOO_SMALL, ["--generator", "cpsat"], "infeasible"),
    ("tight_beam", TOO_SMALL, ["--generator", "beam"], "not_found"),
    ("office_no_time", ROOT / "fixtures" / "office_30.yaml",
     ["--generator", "cpsat", "--params", '{"time_limit": 0.001, "per_solve_min": 0.001, "warm_start": false}'], "timeout"),
]


@pytest.mark.parametrize("name,brief,args,kind", CASES, ids=[c[0] for c in CASES])
def test_every_error_kind_has_its_exit_code(name, brief, args, kind, tmp_path):
    path = brief if isinstance(brief, Path) else tmp_path / f"{name}.yaml"
    if brief is not None and not isinstance(brief, Path):
        path.write_text(brief if isinstance(brief, str) else json.dumps(brief))
    res = cli("generate", path, *args)
    out = json.loads(res.stdout)                       # JSON on stdout whatever happens
    assert (out["error"]["kind"], res.returncode) == (kind, EXIT_CODES[kind]), res.stdout + res.stderr[-500:]
    assert out["error"]["messages"] and all(isinstance(m, str) and m for m in out["error"]["messages"])
    assert "Traceback" not in res.stderr


def test_the_kinds_are_covered_and_their_codes_are_apart():
    assert {c[3] for c in CASES} == set(EXIT_CODES)
    assert len(set(EXIT_CODES.values())) == len(EXIT_CODES) and not set(EXIT_CODES.values()) & {0, 1, 2}


@pytest.mark.parametrize("command", ["realise", "affinity", "export", "floors", "field", "volume"])
def test_every_command_reports_a_bad_brief_the_same_way(command, tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("name: [unclosed")
    args = {"realise": [bad, "p.json"], "affinity": [bad, "p.json"], "export": ["--brief", bad, "--placement", "p.json", "--obj", "o.obj"]}
    res = cli(command, *args.get(command, [bad]))
    assert (json.loads(res.stdout)["error"]["kind"], res.returncode) == ("invalid_brief", EXIT_CODES["invalid_brief"])


# --- versions, --options, --deterministic ------------------------------------------------------------------------
def test_version_prints_both_versions():
    res = cli("--version")
    assert res.returncode == 0
    assert json.loads(res.stdout) == {"spacetope": spacetope.__version__, "contract": CONTRACT}


@pytest.mark.slow
def test_options_returns_the_best_n(tmp_path):
    def run(*extra):
        res = cli("generate", "fixtures/eight_rooms_corridor.yaml", "--out", tmp_path / "o", *extra)
        assert res.returncode == 0, res.stderr[-500:]
        return [o["placement"] for o in json.loads((tmp_path / "o" / "options.json").read_text())["options"]]
    every = run()
    assert len(every) > 3
    assert run("--options", 3) == every[:3]
    assert cli("generate", "fixtures/three_rooms.yaml", "--options", 0).returncode == 2


@pytest.mark.slow
@pytest.mark.parametrize("name", ["eight_rooms_corridor", "two_levels_stair", "school_l_corridor"])
def test_deterministic_repeats_alone_and_under_load(name, tmp_path):
    """One run alone, then two at once: the same options, every coordinate."""
    def start(tag):
        return subprocess.Popen([sys.executable, "-m", "spacetope.cli", "generate", f"fixtures/{name}.yaml", "--generator", "cpsat",
                                 "--deterministic", "--params", '{"time_limit": 6, "k": 3}', "--out", str(tmp_path / tag)],
                                cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert start("a").wait() == 0
    both = [start("b"), start("c")]
    assert [p.wait() for p in both] == [0, 0]
    a, b, c = ([(o["placement"], o["scores"]) for o in json.loads((tmp_path / t / "options.json").read_text())["options"]] for t in "abc")
    assert a and a == b == c


def write_goldens() -> None:
    for name in GOLDENS:
        out = GOLDEN / name
        out.mkdir(parents=True, exist_ok=True)
        res = cli(*golden_args(name, out.relative_to(ROOT)))
        assert res.returncode == 0, res.stdout + res.stderr
        for p in out.iterdir():
            if p.name not in FILES:                    # BREP, selectors, graphs and the second option's files
                p.unlink()


if __name__ == "__main__":
    write_goldens()
