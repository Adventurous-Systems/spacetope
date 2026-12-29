"""F4 gate, Python half: a wish written in the brief editor means what the same wish means in YAML
(docs/AFFINITY_EVALUATION_AND_FRONTEND_PLAN.md §4, lines 3 to 5). The browser half is e2e/tests/authoring.spec.js: it writes the
wishes of e2e/fixtures/f4/wishes.yaml in the editor and must send exactly e2e/fixtures/f4/sent.json, which is read here."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from spacetope import affinity
from spacetope.brief import Brief, load
from spacetope.circulation import prepare
from spacetope.pipeline import generate, rank
from spacetope.solve.registry import GENERATORS

pytestmark = pytest.mark.gate_f4
F4 = Path(__file__).resolve().parents[2] / "e2e" / "fixtures" / "f4"
WITH_WISHES = ["affinity_play", "apartments_four_levels", "eight_rooms_hard", "school_three_levels", "small_hospital"]


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


@pytest.fixture(scope="module")
def sent() -> dict:
    return json.loads((F4 / "sent.json").read_text())


def test_the_editor_sends_the_brief_the_yaml_says(client, sent):
    want = prepare(load(F4 / "wishes.yaml"))[0]
    got = client.post("/api/brief", json=sent)
    assert got.status_code == 200 and got.json()["warnings"] == []
    assert got.json()["brief"] == json.loads(json.dumps(want.to_dict()))
    assert affinity.expand(prepare(Brief.from_dict(sent))[0]) == affinity.expand(want)
    assert {a.kind for a in affinity.expand(want)} >= {"facade", "near", "apart", "touch"}


@pytest.mark.slow
def test_the_same_wishes_give_the_same_beam_options(client, sent):
    options, _, _ = generate(GENERATORS["beam"], load(F4 / "wishes.yaml"), 0, None, "beam")
    want = [[o.ok, {n: b.to_dict() for n, b in o.placement.items()}, o.scores] for o in rank(options)]
    bid = client.post("/api/brief", json=sent).json()["brief_id"]
    job = client.post("/api/generate", json={"brief_id": bid, "generator": "beam", "seed": 0, "wait": True}).json()
    assert job["status"] == "done", job
    got = [[o["ok"], o["placement"], o["scores"]] for o in client.get(f"/api/options/{job['job_id']}").json()]
    assert any(ok for ok, _, _ in want)
    assert got == json.loads(json.dumps(want))


def test_the_wishes_change_the_options(sent):
    """The comparison above would pass on a brief whose wishes nobody reads, so they must make a difference."""
    bare = json.loads((F4 / "eight_rooms_corridor.json").read_text())
    run = lambda d: GENERATORS["beam"](prepare(Brief.from_dict(d))[0], None, 0)
    assert run(sent) != run(bare)


@pytest.mark.parametrize("name", ["eight_rooms_corridor", "affinity_play"])
def test_the_recorded_briefs_are_the_fixtures(fixtures_dir, name):
    assert json.loads((F4 / f"{name}.json").read_text()) == json.loads(json.dumps(load(fixtures_dir / f"{name}.yaml").to_dict()))


@pytest.mark.parametrize("name", WITH_WISHES)
def test_a_fixture_with_wishes_survives_the_api(client, fixtures_dir, name):
    served = client.get(f"/api/fixtures/{name}").json()
    want = prepare(load(fixtures_dir / f"{name}.yaml"))[0].to_dict()
    assert client.post("/api/brief", json=served).json()["brief"] == json.loads(json.dumps(want))


def test_each_message_says_where_its_wish_is(client, sent):
    d = json.loads(json.dumps(sent))
    d["spaces"][2]["affinities"].append({"near": "nowhere"})
    d["spaces"][7]["affinities"][0]["strength"] = "perhaps"
    d["affinities"] += [{"tag": "wet", "rule": "stack"}, {"tag": "quiet", "rule": "braid"},
                        {"between": ["kitchen", "meeting"], "kind": "apart", "strength": "must"}]   # they must also touch
    d["site"]["hemisphere"] = "Q"
    res = client.post("/api/brief", json=d)
    assert res.status_code == 422
    at = {p["code"]: p.get("where") for p in res.json()["detail"]["problems"]}
    assert at == {"affinity_space": [{"space": 2, "index": 1}], "affinity_strength": [{"space": 7, "index": 0}],
                  "affinity_tag": [{"space": None, "index": 1}], "affinity_rule": [{"space": None, "index": 2}],
                  "affinity_conflict": [{"space": None, "index": 3}], "site_hemisphere": [{"site": True}]}


def test_a_warning_about_a_wish_says_where_too(client, sent):
    d = {**sent, "affinities": [*sent["affinities"], {"tag": "wet", "rule": "stack"}]}
    warnings = client.post("/api/brief", json=d).json()["warnings"]
    assert [(w["code"], w["where"]) for w in warnings] == [("affinity_tag", [{"space": None, "index": 1}])]


def test_messages_about_a_brief_without_wishes_are_as_before(client, fixtures_dir):
    d = load(fixtures_dir / "three_levels_core.yaml").to_dict()
    d["circulation"]["stairs"][0]["serves"] = [0, 1]
    problems = client.post("/api/brief", json=d).json()["detail"]["problems"]
    assert problems and all(set(p) == {"code", "message", "severity"} for p in problems)
