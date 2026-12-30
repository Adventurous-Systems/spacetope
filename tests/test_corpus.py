"""The tier-0 corpus builder: even shares, the same file whatever the worker count, a manifest (no kernel)."""
import json
from collections import Counter

import pytest

from spacetope.learn import corpus


def test_small_corpus_is_even_and_independent_of_workers(tmp_path):
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    m = corpus.build(6, a, workers=1, programmes=("clinic", "housing"))
    corpus.build(6, b, workers=3, programmes=("clinic", "housing"))
    assert a.read_bytes() == b.read_bytes()
    assert (tmp_path / "a.jsonl.manifest.json").read_bytes() == (tmp_path / "b.jsonl.manifest.json").read_bytes()
    rows = corpus.load(a)
    assert Counter(r["programme"] for r in rows) == {"clinic": 3, "housing": 3}
    assert all(r["preverified"] and len(r["row_id"]) == 16 for r in rows)
    assert m["rows"] == 6 and json.dumps(m["programmes"]["clinic"]["seeds"])


def test_a_missing_cache_names_the_command(tmp_path):
    with pytest.raises(FileNotFoundError, match="python -m spacetope.learn.corpus build --rows 1000"):
        corpus.load(tmp_path / "none.jsonl")
