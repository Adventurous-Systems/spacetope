"""The network section of a brief: what is refused, and why, before any search (M31 A)."""
import copy
from pathlib import Path

import pytest

from spacetope.brief import Brief, load
from spacetope.circulation import BriefInvalid, prepare

FOLDER = Path(__file__).resolve().parent.parent / "fixtures" / "network"


def written(name):
    return load(FOLDER / f"{name}.yaml").to_dict()


def refused(d) -> str:
    with pytest.raises(BriefInvalid) as e:
        prepare(Brief.from_dict(d))
    return str(e.value)


def change(name, f) -> dict:
    d = copy.deepcopy(written(name))
    f(d["circulation"]["network"], d)
    return d


@pytest.mark.parametrize("name", sorted(p.stem for p in FOLDER.glob("*.yaml")))
def test_expands_once_and_survives_a_round_trip(name):
    brief, _ = prepare(load(FOLDER / f"{name}.yaml"))
    assert brief.grow == "network"
    assert Brief.from_dict(brief.to_dict()).to_dict() == brief.to_dict()


def test_what_is_refused():
    assert "needs a kind" in refused(change("tree_house", lambda n, d: n.update(kind="spiral")))
    assert "access: graph" in refused(change("tree_house", lambda n, d: d["circulation"].update(access="corridor", entry=[])))
    assert "has no loop" in refused(change("ring_office", lambda n, d: n.update(kind="tree")))
    assert "close a loop" in refused(change("ring_office", lambda n, d: n["links"].pop()))
    assert "a ring needs round" in refused(change("ring_office", lambda n, d: n.pop("round")))
    assert "needs court" in refused(change("court_house", lambda n, d: n.pop("court")))
    assert "unknown space attic" in refused(change("tree_house", lambda n, d: n["links"].append(["hall", "attic"])))
    assert "rename the space" in refused(change("tree_house", lambda n, d: n["nodes"].append({"name": "study", "w": 1.2, "l": 3})))
    assert "through: true" in refused(change("open_living", lambda n, d: [s.pop("through", None) for s in d["spaces"] if s["name"] == "kitchen"]))
    assert "one line" in refused(change("enfilade_gallery", lambda n, d: n["links"].append(["gallery_2", "gallery_5"])))


def test_a_passage_is_sized_from_its_rooms():
    brief, _ = prepare(load(FOLDER / "court_house.yaml"))
    for side in "nesw":           # past the longer side of the court and round the corner
        assert brief.space(f"walk_{side}").l >= 6.7 + 1.6
