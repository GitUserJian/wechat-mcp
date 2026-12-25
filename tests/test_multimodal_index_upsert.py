# Copyright (C) 2026 chatvault-mcp contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""
Regression tests for MultimodalIndex._upsert_entry cost and semantics.

The FTS5 shadow table declares doc_key as UNINDEXED, so deleting a document by
doc_key makes SQLite scan every shadow row. These tests pin the rowid-mapped
upsert: per-write work stays constant as the index grows, each doc_key owns
exactly one shadow row, and databases written before the rowid map still work.

All fixtures are synthetic and live under pytest tmp_path.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
import sqlite3
from typing import Any, Dict, List

import pytest

from chatvault_mcp.db.favorites import FavoritesReader
from chatvault_mcp.db.multimodal_index import INDEX_FILENAME, MultimodalIndex

LEGACY_SCHEMA = """
    CREATE TABLE index_entries (
        doc_key TEXT PRIMARY KEY,
        source_kind TEXT NOT NULL,
        session TEXT NOT NULL DEFAULT '',
        source_id TEXT NOT NULL DEFAULT '',
        title TEXT NOT NULL DEFAULT '',
        text TEXT NOT NULL DEFAULT '',
        created_at INTEGER NOT NULL DEFAULT 0,
        indexed_at INTEGER NOT NULL DEFAULT 0,
        backend TEXT NOT NULL DEFAULT '',
        metadata_json TEXT NOT NULL DEFAULT '{}'
    );
    CREATE VIRTUAL TABLE index_fts USING fts5(
        doc_key UNINDEXED,
        source_kind UNINDEXED,
        session UNINDEXED,
        title,
        text,
        tokenize='trigram'
    );
"""


def _seed_documents(idx: MultimodalIndex, count: int, *, prefix: str = "doc") -> None:
    """Insert *count* synthetic documents through the real upsert path."""
    with contextlib.closing(idx._connect_rw()) as conn:
        for i in range(count):
            idx._upsert_entry(
                conn,
                doc_key=f"{prefix}:{i}",
                source_kind="favorite",
                session="wxid_alice",
                source_id=str(i),
                title=f"synthetic title {i}",
                text=f"synthetic body payload number {i}",
                created_at=1700000000 + i,
                backend="seed",
            )
        conn.commit()


def _count_upsert_vm_steps(idx: MultimodalIndex, doc_key: str) -> int:
    """Return the SQLite VM steps consumed by one upsert of an existing doc_key."""
    with contextlib.closing(idx._connect_rw()) as conn:
        counter = {"steps": 0}

        def _progress() -> int:
            counter["steps"] += 1
            return 0

        conn.set_progress_handler(_progress, 1)
        try:
            idx._upsert_entry(
                conn,
                doc_key=doc_key,
                source_kind="favorite",
                session="wxid_alice",
                source_id="probe",
                title="synthetic title probe",
                text="synthetic body payload probe",
                created_at=1700000000,
                backend="probe",
            )
        finally:
            conn.set_progress_handler(None, 0)
        conn.commit()
    return counter["steps"]


def _table_counts(idx: MultimodalIndex) -> Dict[str, int]:
    with contextlib.closing(idx._connect_rw()) as conn:
        return {
            "entries": int(conn.execute("SELECT COUNT(*) FROM index_entries;").fetchone()[0]),
            "fts": int(conn.execute("SELECT COUNT(*) FROM index_fts;").fetchone()[0]),
            "map": int(conn.execute("SELECT COUNT(*) FROM index_fts_rowids;").fetchone()[0]),
        }


def test_upsert_cost_does_not_grow_with_index_size(tmp_path: Path) -> None:
    """Per-write work must stay flat; a doc_key scan would grow with the row count."""
    small = MultimodalIndex(tmp_path / "small")
    small._ensure_schema()
    _seed_documents(small, 200)
    small_steps = _count_upsert_vm_steps(small, "doc:100")

    large = MultimodalIndex(tmp_path / "large")
    large._ensure_schema()
    _seed_documents(large, 5000)
    large_steps = _count_upsert_vm_steps(large, "doc:2500")

    assert small_steps > 0
    # A full shadow scan would cost roughly 25x more on the larger index.
    assert large_steps <= small_steps * 2


def test_repeated_upserts_keep_one_shadow_row_per_document(tmp_path: Path) -> None:
    idx = MultimodalIndex(tmp_path)
    idx._ensure_schema()
    _seed_documents(idx, 25)

    for round_no in range(3):
        _seed_documents(idx, 25, prefix=f"round{round_no}")
        _seed_documents(idx, 25)

    counts = _table_counts(idx)
    assert counts["entries"] == 100
    assert counts["fts"] == 100
    assert counts["map"] == 100

    with contextlib.closing(idx._connect_rw()) as conn:
        duplicated = conn.execute(
            "SELECT doc_key, COUNT(*) AS c FROM index_fts GROUP BY doc_key HAVING c > 1;"
        ).fetchall()
    assert duplicated == []


def test_updated_document_is_only_searchable_with_new_text(tmp_path: Path) -> None:
    idx = MultimodalIndex(tmp_path)
    idx._ensure_schema()
    _seed_documents(idx, 5)

    with contextlib.closing(idx._connect_rw()) as conn:
        idx._upsert_entry(
            conn,
            doc_key="doc:2",
            source_kind="favorite",
            session="wxid_alice",
            source_id="2",
            title="synthetic title 2",
            text="replacement payload marker",
            created_at=1700000002,
            backend="update",
        )
        conn.commit()

    assert _table_counts(idx)["fts"] == 5

    old_hit = idx.search("payload number 2")
    assert old_hit["total"] == 0

    new_hit = idx.search("replacement payload")
    assert new_hit["total"] == 1
    assert new_hit["results"][0]["doc_key"] == "doc:2"


def test_legacy_database_without_rowid_map_is_migrated(tmp_path: Path) -> None:
    """A database written before the rowid map must keep its rows and stay updatable."""
    index_path = tmp_path / INDEX_FILENAME
    with contextlib.closing(sqlite3.connect(index_path)) as conn:
        conn.executescript(LEGACY_SCHEMA)
        legacy_rows: List[Dict[str, Any]] = [
            {
                "rowid": 7,
                "doc_key": "fav:1",
                "title": "legacy alpha document",
                "text": "obsoletealpha body payload",
                "created_at": 1710000100,
            },
            {
                "rowid": 42,
                "doc_key": "fav:2",
                "title": "legacy beta document",
                "text": "legacybeta body payload",
                "created_at": 1710000200,
            },
        ]
        for row in legacy_rows:
            conn.execute(
                """
                INSERT INTO index_entries(
                    doc_key, source_kind, session, source_id, title, text,
                    created_at, indexed_at, backend, metadata_json
                ) VALUES (?, 'favorite', 'wxid_legacy', ?, ?, ?, ?, 1710000000, 'legacy', '{}');
                """,
                (row["doc_key"], row["doc_key"], row["title"], row["text"], row["created_at"]),
            )
            conn.execute(
                "INSERT INTO index_fts(rowid, doc_key, source_kind, session, title, text) "
                "VALUES (?, ?, 'favorite', 'wxid_legacy', ?, ?);",
                (row["rowid"], row["doc_key"], row["title"], row["text"]),
            )
        conn.commit()

    fav_dir = tmp_path / "favorite"
    fav_dir.mkdir()
    with contextlib.closing(sqlite3.connect(fav_dir / "favorite.db")) as db, db:
        db.execute(
            "CREATE TABLE fav_db_item(local_id INT PRIMARY KEY, server_id INT, type INT, "
            "update_time INT, content TEXT, source_id TEXT, fromusr TEXT, realchatname TEXT, star INT);"
        )
        db.execute(
            "INSERT INTO fav_db_item VALUES(1, 100, 8, 1710000100, "
            "'<favitem><datatitle>legacy alpha document</datatitle>"
            "<datadesc>refreshedalpha body payload</datadesc></favitem>', 's1', '', '', 0);"
        )
        db.execute(
            "INSERT INTO fav_db_item VALUES(3, 300, 8, 1710000300, "
            "'<favitem><datatitle>fresh gamma document</datatitle>"
            "<datadesc>freshgamma body payload</datadesc></favitem>', 's3', '', '', 0);"
        )
        db.commit()

    idx = MultimodalIndex(tmp_path)
    report = idx.index_favorites(FavoritesReader(tmp_path))
    assert report["status"] == "ok"
    assert report["indexed"] == 2

    counts = _table_counts(idx)
    assert counts["entries"] == 3
    assert counts["fts"] == 3
    assert counts["map"] == 3

    # The pre-existing legacy row must be replaced in place, never duplicated.
    assert idx.search("obsoletealpha")["total"] == 0
    assert idx.search("refreshedalpha")["total"] == 1
    assert idx.search("legacybeta")["total"] == 1
    assert idx.search("freshgamma")["total"] == 1

    with contextlib.closing(idx._connect_rw()) as conn:
        rowids = dict(conn.execute("SELECT doc_key, fts_rowid FROM index_fts_rowids;").fetchall())
        shadow = dict(conn.execute("SELECT doc_key, rowid FROM index_fts;").fetchall())
    assert rowids == shadow
    assert rowids["fav:2"] == 42


def test_search_results_are_unaffected_by_rowid_mapping(tmp_path: Path) -> None:
    idx = MultimodalIndex(tmp_path)
    idx._ensure_schema()
    _seed_documents(idx, 30)

    hits = idx.search("synthetic body payload")
    assert hits["available"] is True
    assert hits["total"] == 30
    assert len({item["doc_key"] for item in hits["results"]}) == len(hits["results"])

    filtered = idx.search("synthetic body payload", kind="favorite", session="wxid_alice")
    assert filtered["total"] == 30
    assert all(item["source_kind"] == "favorite" for item in filtered["results"])


@pytest.mark.parametrize("case", ["legacy_update", "legacy_insert", "wrong_owner", "missing_map"])
def test_mixed_writers_preserve_exactly_one_current_hit(tmp_path: Path, case: str) -> None:
    idx = MultimodalIndex(tmp_path)
    idx._ensure_schema()
    _seed_documents(idx, 2)
    key = "legacy:0" if case == "legacy_insert" else "doc:0"
    with contextlib.closing(idx._connect_rw()) as conn, conn:
        if case.startswith("legacy"):
            # The pre-migration writer replaced the FTS row without touching the map.
            conn.execute(
                "INSERT INTO index_entries(doc_key, source_kind, text) VALUES (?, 'favorite', 'obsolete') "
                "ON CONFLICT(doc_key) DO UPDATE SET text=excluded.text", (key,)
            )
            conn.execute("DELETE FROM index_fts WHERE doc_key=?", (key,))
            conn.execute("INSERT INTO index_fts(doc_key, text) VALUES (?, 'obsolete')", (key,))
        elif case == "wrong_owner":
            conn.execute("UPDATE index_fts_rowids SET fts_rowid=2 WHERE doc_key=?", (key,))
        else:
            conn.execute("DELETE FROM index_fts_rowids WHERE doc_key=?", (key,))

    idx._ensure_schema()
    with contextlib.closing(idx._connect_rw()) as conn, conn:
        idx._upsert_entry(conn, doc_key=key, source_kind="favorite", session="", source_id="0",
                          title="", text="current", created_at=1, backend="test")

    assert idx.search("obsolete")["total"] == 0
    assert idx.search("current")["total"] == 1
    assert idx.search("synthetic")["total"] == (2 if case == "legacy_insert" else 1)
    with contextlib.closing(idx._connect_ro()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM index_fts WHERE doc_key=?", (key,)).fetchone()[0] == 1
        assert conn.execute(
            "SELECT COUNT(*) FROM index_fts_rowids m LEFT JOIN index_fts f ON f.rowid=m.fts_rowid "
            "WHERE f.doc_key IS NOT m.doc_key"
        ).fetchone()[0] == 0


def test_migration_uses_canonical_text_even_if_stale_row_is_newer(tmp_path: Path) -> None:
    idx = MultimodalIndex(tmp_path)
    idx._ensure_schema()
    _seed_documents(idx, 3)
    with contextlib.closing(idx._connect_rw()) as conn, conn:
        conn.execute("DROP TABLE index_fts_rowids")
        conn.execute("INSERT INTO index_fts(doc_key, text) VALUES('doc:0', 'obsolete')")
        conn.execute("DELETE FROM index_fts WHERE doc_key='doc:1'")
        conn.execute("INSERT INTO index_fts(doc_key, text) VALUES('orphan', 'obsolete')")
    idx._ensure_schema()
    idx._ensure_schema()
    assert _table_counts(idx) == {"entries": 3, "fts": 3, "map": 3}
    assert idx.search("synthetic")["total"] == 3
    assert idx.search("obsolete")["total"] == 0


def test_read_only_search_filters_legacy_duplicates_before_paging(tmp_path: Path) -> None:
    idx = MultimodalIndex(tmp_path)
    idx._ensure_schema()
    _seed_documents(idx, 3)
    with contextlib.closing(idx._connect_rw()) as conn, conn:
        conn.execute("DELETE FROM index_fts_rowids WHERE doc_key='doc:2'")
        conn.execute("INSERT INTO index_fts SELECT * FROM index_fts WHERE doc_key='doc:2'")
        conn.execute("INSERT INTO index_fts(doc_key,text) VALUES ('doc:2', 'obsolete')")
    assert idx.search("obsolete")["total"] == 0
    page = idx.search("synthetic", limit=1, offset=1)
    assert page["total"] == 3
    assert [item["doc_key"] for item in page["results"]] == ["doc:1"]
    assert _table_counts(idx) == {"entries": 3, "fts": 5, "map": 2}
