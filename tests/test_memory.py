"""memory: notes found by keywords with no setup, by meaning when embeddings are set, markdown folders indexed."""
import _harness_env  # noqa: F401  throwaway config + state (must be first)
import io
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hub"))
import pytest  # noqa: E402

import memory  # noqa: E402

TOPICS = {"printer": [1, 0, 0], "toner": [1, 0, 0], "laser": [0.9, 0.1, 0], "dog": [0, 1, 0], "walk": [0, 1, 0],
          "tax": [0, 0, 1]}


def fake_embedder(calls=None, fail=False):
    """A tiny OpenAI-style /v1/embeddings: a word's topic vector, summed over the words it knows."""
    def opener(req, timeout=0):
        if fail:
            raise OSError("connection refused")
        body = json.loads(req.data)
        if calls is not None:
            calls.append(body)
        data = []
        for i, t in enumerate(body["input"]):
            v = [0.0, 0.0, 0.0]
            for w in t.lower().replace(".", " ").split():
                for k, tv in TOPICS.items():
                    if w.startswith(k):
                        v = [a + b for a, b in zip(v, tv)]
            data.append({"index": i, "embedding": v if any(v) else [0.01, 0.01, 0.01]})
        return io.BytesIO(json.dumps({"data": data}).encode())
    return opener


EMB = {"embed_url": "http://127.0.0.1:9/v1/embeddings", "embed_model": "m"}


@pytest.fixture
def db():
    return os.path.join(tempfile.mkdtemp(), "m.db")


def test_keywords_work_with_no_setup(db):
    memory.remember("The Wi-Fi password for guests is on the fridge", "home", db=db, s={})
    memory.remember("Dentist on Friday at 3pm", db=db, s={})
    r = memory.search("where is the wifi password?", db=db, s={})
    assert r["mode"] == "keywords" and r["results"][0]["text"].startswith("The Wi-Fi")
    assert "warning" not in r


def test_meaning_finds_what_keywords_miss(db):
    memory.remember("The Brother laser is out of toner", db=db, s=EMB, opener=fake_embedder())
    memory.remember("Walk the dog at noon", db=db, s=EMB, opener=fake_embedder())
    assert memory.search("printer", db=db, s={})["results"] == []                 # no shared word
    r = memory.search("printer", db=db, s=EMB, opener=fake_embedder())
    assert r["mode"] == "keywords+meaning" and r["results"][0]["text"].startswith("The Brother")


def test_endpoint_down_is_said_and_keywords_still_answer(db):
    r1 = memory.remember("Renew the car tax in March", db=db, s=EMB, opener=fake_embedder(fail=True))
    assert "not embedded" in r1["warning"]
    r = memory.search("car tax", db=db, s=EMB, opener=fake_embedder(fail=True))
    assert r["results"][0]["id"] == r1["id"] and "unavailable" in r["warning"]
    calls = []
    memory.reindex(db=db, s=EMB, opener=fake_embedder(calls))                     # fills the gap later
    assert calls and calls[0]["input"] == ["Renew the car tax in March"]
    assert memory.search("tax", db=db, s=EMB, opener=fake_embedder())["mode"] == "keywords+meaning"


def test_duplicates_forget_and_bring_back(db):
    a = memory.remember("Owner prefers short replies", db=db, s={})
    assert memory.remember("Owner prefers short replies", db=db, s={}) == {"id": a["id"], "duplicate": True}
    memory.forget(a["id"], db=db)
    assert memory.search("short replies", db=db, s={})["results"] == []
    assert memory.recent(db=db) == []
    with pytest.raises(memory.MemoryError_):
        memory.forget(a["id"], db=db)                                              # already forgotten
    assert memory.remember("Owner prefers short replies", db=db, s={})["id"] == a["id"]
    assert memory.search("short replies", db=db, s={})["results"][0]["id"] == a["id"]


def test_refusals(db):
    for bad in (lambda: memory.remember("  ", db=db, s={}), lambda: memory.search(" ", db=db, s={}),
                lambda: memory.remember("x" * (memory.TEXT_MAX + 1), db=db, s={})):
        with pytest.raises(memory.MemoryError_):
            bad()
    assert memory.search("!!!", db=db, s={})["results"] == []                      # punctuation only: no crash


def test_markdown_folders_are_indexed_updated_and_dropped(db):
    d = tempfile.mkdtemp()
    p = os.path.join(d, "proj", "memory", "printer.md")
    os.makedirs(os.path.dirname(p))
    open(p, "w").write("# Printer\n\nThe office printer is on the second floor.\n\nIt jams on thick paper.\n")
    s = {"folders": [d]}
    assert memory.reindex(db=db, s=s)["files_indexed"] == 1
    assert memory.search("second floor", db=db, s=s)["results"][0]["source"] == p
    assert memory.reindex(db=db, s=s)["files_indexed"] == 0                         # unchanged: skipped
    time.sleep(0.01)
    open(p, "w").write("The office printer moved to the basement.\n")
    os.utime(p, (time.time() + 5, time.time() + 5))
    assert memory.reindex(db=db, s=s)["files_indexed"] == 1
    assert memory.search("second floor", db=db, s=s)["results"] == []
    assert memory.search("basement", db=db, s=s)["results"]
    os.remove(p)
    assert memory.reindex(db=db, s=s)["files_removed"] == 1
    assert memory.search("basement", db=db, s=s)["results"] == []
