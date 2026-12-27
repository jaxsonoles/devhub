from datetime import UTC, datetime, timedelta

import pytest

from devhub.store import Store, TodoError, parse_issue_ref


def test_error_keeps_last_good_payload(tmp_path):
    store = Store(tmp_path / "hub.db")
    store.put("repo:o/r", {"n": 1})
    store.put_error("repo:o/r", "boom")
    snap = store.get("repo:o/r")
    assert snap["data"] == {"n": 1} and snap["error"] == "boom"
    store.put("repo:o/r", {"n": 2})
    assert store.get("repo:o/r")["error"] is None


def test_metrics_written_on_change_or_hourly(tmp_path):
    store = Store(tmp_path / "hub.db")
    t0 = datetime(2026, 11, 8, tzinfo=UTC)
    store.record_metrics({"open": 5}, t0)
    store.record_metrics({"open": 5}, t0 + timedelta(minutes=2))   # unchanged -> skipped
    store.record_metrics({"open": 4}, t0 + timedelta(minutes=4))   # changed -> kept
    store.record_metrics({"open": 4}, t0 + timedelta(minutes=70))  # heartbeat -> kept
    points = store.history("open", t0 - timedelta(days=1))
    assert [p["value"] for p in points] == [5, 4, 4]


# --- to-dos ------------------------------------------------------------------


def test_todos_add_to_the_bottom_of_their_own_scope(tmp_path):
    store = Store(tmp_path / "hub.db")
    a = store.add_todo("global", "  Renew   the domain ")
    b = store.add_todo("global", "Write release notes")
    c = store.add_todo("web", "Fix the footer", ("o/web", 12))
    assert a["title"] == "Renew the domain"  # whitespace collapsed
    assert [t["id"] for t in store.todos("global")] == [a["id"], b["id"]]
    assert [t["id"] for t in store.todos("web")] == [c["id"]]
    assert c["link"] == {"repo": "o/web", "number": 12, "url": "https://github.com/o/web/issues/12"}
    assert len(store.todos()) == 3


def test_todo_complete_rename_relink_and_delete(tmp_path):
    store = Store(tmp_path / "hub.db")
    t = store.add_todo("global", "One", ("o/r", 1))
    done = store.update_todo(t["id"], done=True)
    assert done["done"] is True and done["done_at"]
    assert store.update_todo(t["id"], done=False)["done_at"] is None
    assert store.update_todo(t["id"], title="Uno")["link"]["number"] == 1  # link untouched
    assert store.update_todo(t["id"], link=None)["link"] is None
    assert store.update_todo(t["id"], link=("o/r", 7))["link"]["number"] == 7
    assert store.delete_todo(t["id"]) is True
    assert store.delete_todo(t["id"]) is False
    assert store.update_todo(t["id"], title="x") is None


def test_reorder_puts_listed_ids_first_and_keeps_the_rest(tmp_path):
    store = Store(tmp_path / "hub.db")
    ids = [store.add_todo("global", f"t{i}")["id"] for i in range(4)]
    other = store.add_todo("web", "elsewhere")["id"]
    assert [t["id"] for t in store.reorder_todos("global", [ids[2], ids[0]])] == [ids[2], ids[0], ids[1], ids[3]]
    with pytest.raises(TodoError):
        store.reorder_todos("global", [other])  # not in this scope
    with pytest.raises(TodoError):
        store.reorder_todos("global", [ids[0], ids[0]])
    # A new to-do still lands at the bottom after a reorder.
    last = store.add_todo("global", "last")["id"]
    assert store.todos("global")[-1]["id"] == last


def test_todo_titles_are_validated(tmp_path):
    store = Store(tmp_path / "hub.db")
    with pytest.raises(TodoError):
        store.add_todo("global", "   ")
    with pytest.raises(TodoError):
        store.add_todo("global", "x" * 301)


def test_todos_survive_a_restart(tmp_path):
    Store(tmp_path / "hub.db").add_todo("global", "persist me")
    assert [t["title"] for t in Store(tmp_path / "hub.db").todos("global")] == ["persist me"]


@pytest.mark.parametrize(("text", "default", "expected"), [
    ("#12", "o/r", ("o/r", 12)),
    ("acme/api#7", "o/r", ("acme/api", 7)),
    ("https://github.com/acme/api/issues/31", None, ("acme/api", 31)),
    ("https://github.com/acme/api/pull/9#discussion_r1", None, ("acme/api", 9)),
    ("", "o/r", None),
])
def test_parse_issue_ref(text, default, expected):
    assert parse_issue_ref(text, default) == expected


@pytest.mark.parametrize(("text", "default"), [
    ("#12", None),                       # a bare number needs an app's repo
    ("https://evil.example/o/r/issues/1", "o/r"),
    ("12", "o/r"),
    ("javascript:alert(1)", "o/r"),
])
def test_parse_issue_ref_rejects(text, default):
    with pytest.raises(TodoError):
        parse_issue_ref(text, default)
