"""The door look-ahead on plans small enough to check by hand (M31 C1)."""
from spacetope.brief import Brief
from spacetope.circulation import prepare
from spacetope.solve.ahead import Ahead
from spacetope.solve.grid import Box


def brief(rooms, contacts, entry="hall", envelope=None):
    d = {"name": "t", "levels": 1, "level_height": 3, "grow": "hub",
         "circulation": {"access": "graph", "doors": {"room": {"w": 0.9, "h": 2.1}, "jamb": 0.1}, "entry": [{"space": entry, "from": "exterior"}]},
         "spaces": [{"name": n, "w": w, "l": l, "h": 3, "program": "room", "through": n in ("hall", "living")} for n, w, l in rooms],
         "contacts": contacts}
    if envelope:
        d["envelope"] = envelope
    return prepare(Brief.from_dict(d))[0]


def box(x, y, w, l):
    return Box(x, y, 0, w, l, 3000)


ROOMS = [("hall", 2, 2), ("a", 3, 3), ("b", 3, 3), ("c", 3, 3)]
STAR = [["hall", "a"], ["hall", "b"], ["hall", "c"]]


def test_a_door_that_was_missed_is_seen():
    ah = Ahead(brief(ROOMS, STAR), [r[0] for r in ROOMS], 900)
    assert ah.broken({"hall": box(0, 0, 2000, 2000), "a": box(2000, 0, 3000, 3000)}) is None
    grazing = {"hall": box(0, 0, 2000, 2000), "a": box(2000, 1500, 3000, 3000)}      # 0.5 m of wall, a door needs 1.1
    assert ah.broken(grazing) == "hall"


def test_a_space_that_must_reach_two_others_needs_a_place_for_both():
    rooms = [("hall", 2, 2), ("living", 4, 4), ("kitchen", 3, 3)]
    ah = Ahead(brief(rooms, [["hall", "living"], ["hall", "kitchen"], ["living", "kitchen"]]), [r[0] for r in rooms], 900)
    near = {"hall": box(0, 0, 2000, 2000), "living": box(2000, 0, 4000, 4000)}
    assert ah.fits("kitchen", [("hall",), ("living",)], near)
    far = {"hall": box(0, 0, 2000, 2000), "living": box(9000, 0, 4000, 4000)}
    assert not ah.fits("kitchen", [("hall",), ("living",)], far)


def test_the_envelope_counts():
    rooms = [("hall", 2, 2), ("a", 3, 3)]
    placed = {"hall": box(0, 0, 2000, 2000)}
    roomy, tight = ({"w": s, "l": s, "h": 3} for s in (5, 4))
    for env, fits in ((roomy, True), (tight, False)):
        ah = Ahead(brief(rooms, [["hall", "a"]], envelope=env), ["hall", "a"], 900, {k: int(v * 1000) for k, v in env.items()})
        assert ah.fits("a", [("hall",)], placed) is fits


def test_wall_is_counted_for_everyone_waiting_and_the_front_door():
    rooms = [("hall", 2, 2), *((n, 3, 3) for n in "abcde")]
    ah = Ahead(brief(rooms, [["hall", n] for n in "abcde"]), [r[0] for r in rooms], 900)
    placed = {"hall": box(0, 0, 2000, 2000), "a": box(2000, 0, 3000, 3000), "b": box(-3000, 0, 3000, 3000)}
    assert ah.room_for("hall", ["c"], placed)              # two sides free: one room and the front door
    assert not ah.room_for("hall", ["c", "d"], placed)     # two rooms and the front door do not fit on two 2 m sides
