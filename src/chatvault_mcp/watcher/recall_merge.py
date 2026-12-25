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

"""Pure read-only loader and inline chronological merger for archived recalled messages."""
from __future__ import annotations

import contextlib
from dataclasses import dataclass
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from chatvault_mcp.db.message_format import (
    format_message_for_agent,
    strip_group_sender_prefix,
)
from chatvault_mcp.db.reader import MSG_TYPE_NAMES, fmt_time
from chatvault_mcp.watcher.recall import TYPE_REVOKE, TYPE_SYSMSG, RecallArchive, _safe_int

_COMPACT_OPTIONAL_KEYS = (
    "quoted",
    "title",
    "url",
    "file_name",
    "file_size",
    "duration_sec",
    "app_name",
    "location",
)


@dataclass(frozen=True)
class RecalledRecord:
    """Immutable archived recall record loaded read-only from recall-archive.sqlite."""

    server_id: int
    session: str
    sender: str
    sender_wxid: str
    content: str
    created_at: int
    recalled_at: int
    source: str
    seq: int
    media_path: Optional[str] = None
    chatroom_id: Optional[str] = None

    @property
    def original_time(self) -> int:
        return self.created_at if self.created_at > 0 else self.recalled_at


def infer_message_type(raw_content: str, *, sender_wxid: Optional[str] = None) -> int:
    """Infer a WeChat message type integer from raw archived message content."""
    body = strip_group_sender_prefix(str(raw_content or ""), sender_wxid=sender_wxid)
    low = body.lower()
    if "<appmsg" in low or "<refermsg" in low:
        return 49
    if "<img" in low:
        return 3
    if "<emoji" in low:
        return 47
    if "<voicemsg" in low:
        return 34
    if "<videomsg" in low:
        return 43
    if "<location" in low:
        return 48
    if "<sysmsg" in low or "<revokemsg" in low:
        return 10000
    if "<voip" in low:
        return 50
    if "<msg" in low and ("nickname=" in low or "username=" in low):
        return 42
    if body.lstrip().startswith("<"):
        return 99
    return 1


@dataclass(frozen=True)
class WindowBounds:
    """Timestamp window bounds supporting both closed and half-open page intervals."""

    low: Optional[int] = None
    high: Optional[int] = None
    low_inclusive: bool = True
    high_inclusive: bool = True

    def contains(self, ts: int) -> bool:
        if self.low is not None:
            if self.low_inclusive:
                if ts < self.low:
                    return False
            elif ts <= self.low:
                return False
        if self.high is not None:
            if self.high_inclusive:
                if ts > self.high:
                    return False
            elif ts >= self.high:
                return False
        return True


def _normalize_window_bounds(
    window_bounds: Optional[WindowBounds | Tuple[Optional[int], Optional[int]]],
) -> Optional[WindowBounds]:
    if window_bounds is None or isinstance(window_bounds, WindowBounds):
        return window_bounds
    w_min, w_max = window_bounds
    return WindowBounds(low=w_min, high=w_max, low_inclusive=True, high_inclusive=True)


def compute_page_window_bounds(
    messages: Sequence[Mapping[str, Any]],
    *,
    order: str = "asc",
    offset: int = 0,
    has_more: bool = False,
    latest: bool = False,
    prev_page_tail_ts: Optional[int] = None,
) -> Optional[WindowBounds]:
    """Compute half-open page timestamp bounds so recalls between pages are neither dropped nor duplicated."""
    ts_vals = [
        _safe_int(m.get("create_time") or m.get("ts"), 0)
        for m in messages
        if _safe_int(m.get("create_time") or m.get("ts"), 0) > 0
    ]
    if not ts_vals:
        if prev_page_tail_ts is not None:
            if order == "desc":
                return WindowBounds(low=None, high=prev_page_tail_ts, high_inclusive=False)
            return WindowBounds(low=prev_page_tail_ts, low_inclusive=False, high=None)
        return None
    min_ts = min(ts_vals)
    max_ts = max(ts_vals)
    if latest:
        return WindowBounds(low=min_ts, low_inclusive=True, high=None) if has_more else None
    if offset == 0 and prev_page_tail_ts is None and not has_more:
        return None
    if order == "desc":
        low = min_ts if has_more else None
        if prev_page_tail_ts is not None:
            return WindowBounds(
                low=low,
                low_inclusive=True,
                high=prev_page_tail_ts,
                high_inclusive=False,
            )
        high = max_ts if offset > 0 else None
        return WindowBounds(low=low, low_inclusive=True, high=high, high_inclusive=True)
    high = max_ts if has_more else None
    if prev_page_tail_ts is not None:
        return WindowBounds(
            low=prev_page_tail_ts,
            low_inclusive=False,
            high=high,
            high_inclusive=True,
        )
    low = min_ts if offset > 0 else None
    return WindowBounds(low=low, low_inclusive=True, high=high, high_inclusive=True)


def load_recalls_readonly(
    archive_path: Path,
    *,
    session: Optional[str] = None,
    since_time: Optional[int] = None,
    until_time: Optional[int] = None,
) -> List[RecalledRecord]:
    """Read archived recalls strictly read-only without ever creating files or directories."""
    path = Path(archive_path)
    if path.is_symlink():
        raise sqlite3.OperationalError("Symlinked recall archive is not permitted")
    if not path.is_file():
        return []

    uri = f"{path.resolve().as_uri()}?mode=ro"
    with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=5.0)) as db:
        db.execute("PRAGMA busy_timeout = 5000;")
        cols = {str(r[1]) for r in db.execute("PRAGMA table_info(recalls)").fetchall()}
        if not cols or "server_id" not in cols or "session" not in cols:
            return []

        has_created = "created_at" in cols
        has_sender = "sender" in cols
        has_sender_wxid = "sender_wxid" in cols
        has_source = "source" in cols
        has_seq = "seq" in cols
        has_media = "media_path" in cols
        has_chatroom = "chatroom_id" in cols

        time_expr = "COALESCE(NULLIF(created_at, 0), recalled_at)" if has_created else "recalled_at"
        order_parts = [f"{time_expr} ASC"]
        if has_seq:
            order_parts.append("COALESCE(seq, 0) ASC")
        order_parts.append("COALESCE(server_id, 0) ASC")
        select_cols = [
            "server_id",
            "session",
            "sender" if has_sender else "''",
            "sender_wxid" if has_sender_wxid else "''",
            "content",
            "created_at" if has_created else "0",
            "recalled_at",
            "source" if has_source else "''",
            "seq" if has_seq else "0",
            "media_path" if has_media else "NULL",
            "chatroom_id" if has_chatroom else "NULL",
        ]

        sql = f"SELECT {', '.join(select_cols)} FROM recalls"
        where: List[str] = []
        params: List[Any] = []
        if session:
            if has_chatroom:
                where.append("(session = ? OR chatroom_id = ?)")
                params.extend([session, session])
            else:
                where.append("session = ?")
                params.append(session)
        if since_time is not None:
            where.append(f"{time_expr} >= ?")
            params.append(int(since_time))
        if until_time is not None:
            where.append(f"{time_expr} <= ?")
            params.append(int(until_time))
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY " + ", ".join(order_parts)

        rows = db.execute(sql, params).fetchall()

    records: List[RecalledRecord] = []
    for row in rows:
        media_raw = RecallArchive._sanitize_media_path(row[9])
        media_clean = str(media_raw) if isinstance(media_raw, str) and media_raw else None
        chatroom_val = str(row[10]) if row[10] else None
        records.append(
            RecalledRecord(
                server_id=_safe_int(row[0], 0),
                session=str(row[1] or ""),
                sender=str(row[2] or ""),
                sender_wxid=str(row[3] or ""),
                content=str(row[4] or ""),
                created_at=_safe_int(row[5], 0),
                recalled_at=_safe_int(row[6], 0),
                source=str(row[7] or ""),
                seq=_safe_int(row[8], 0),
                media_path=media_clean,
                chatroom_id=chatroom_val,
            )
        )
    return records


def _format_recalled_content(
    raw_content: str,
    msg_type: int,
    sender_wxid: str,
    *,
    compact: bool,
) -> Tuple[str, Dict[str, Any]]:
    if not compact:
        return raw_content, {}
    fmt = format_message_for_agent(
        raw_content,
        msg_type,
        0,
        sender_wxid=sender_wxid or None,
    )
    extras: Dict[str, Any] = {
        "content_kind": fmt["kind"],
        "is_compact_summary": fmt["is_compact_summary"],
    }
    for key in _COMPACT_OPTIONAL_KEYS:
        if key in fmt:
            extras[key] = fmt[key]
    return fmt["text"], extras


def _matches_sender_filter(rec: RecalledRecord, sender: Optional[str]) -> bool:
    if sender is None:
        return True
    s_raw = sender.strip()
    if not s_raw:
        return True
    s_low = s_raw.lower()
    return (
        rec.sender_wxid == s_raw
        or s_low in rec.sender_wxid.lower()
        or s_low in rec.sender.lower()
    )


def _matches_session(rec: RecalledRecord, session: Optional[str]) -> bool:
    if session is None:
        return True
    return rec.session == session or rec.chatroom_id == session


def merge_recalls_inline(
    messages: Sequence[Mapping[str, Any]],
    recalls: Sequence[RecalledRecord],
    *,
    session: Optional[str] = None,
    order: str = "asc",
    compact: bool = False,
    since_time: Optional[int] = None,
    until_time: Optional[int] = None,
    window_bounds: Optional[WindowBounds | Tuple[Optional[int], Optional[int]]] = None,
    sender: Optional[str] = None,
    type_: Optional[int] = None,
    query: Optional[str] = None,
    suppress_revoke_tips: bool = True,
    timeline_sort: bool = False,
) -> List[Dict[str, Any]]:
    """Restore archived recalls in-place at their original chronological position."""
    if not recalls:
        return [dict(m) for m in messages]

    scoped_recalls = [r for r in recalls if _matches_session(r, session)]
    if not scoped_recalls:
        return [dict(m) for m in messages]

    recalls_by_id: Dict[int, RecalledRecord] = {
        r.server_id: r for r in scoped_recalls if r.server_id > 0
    }
    existing_sids: Set[int] = {
        _safe_int(m.get("server_id"), 0)
        for m in messages
        if _safe_int(m.get("server_id"), 0) > 0
    }

    norm_bounds = _normalize_window_bounds(window_bounds)
    q_fold = (query or "").strip().casefold()
    prepared_insertions: Dict[int, Tuple[RecalledRecord, int, str, Dict[str, Any]]] = {}
    prepared_sids: Set[int] = set()
    for idx, rec in enumerate(scoped_recalls):
        if not rec.content or not rec.content.strip():
            continue
        orig_ts = rec.original_time
        if since_time is not None and orig_ts < since_time:
            continue
        if until_time is not None and orig_ts > until_time:
            continue
        if norm_bounds is not None and not norm_bounds.contains(orig_ts):
            continue
        if not _matches_sender_filter(rec, sender):
            continue
        inferred_type = infer_message_type(rec.content, sender_wxid=rec.sender_wxid or None)
        if type_ is not None and inferred_type != type_:
            continue
        formatted_text, compact_extras = _format_recalled_content(
            rec.content, inferred_type, rec.sender_wxid, compact=compact
        )
        if q_fold and (q_fold not in rec.content.casefold() and q_fold not in formatted_text.casefold()):
            continue
        prepared_insertions[idx] = (rec, inferred_type, formatted_text, compact_extras)
        if rec.server_id > 0:
            prepared_sids.add(rec.server_id)

    # Targets that will actually be represented in the merged output (either in-place or inserted).
    visible_target_ids: Set[int] = prepared_sids | (
        existing_sids & set(recalls_by_id.keys())
    )
    allow_tip_suppression = suppress_revoke_tips and (
        type_ is None or type_ not in (TYPE_SYSMSG, TYPE_REVOKE)
    )

    # Compacted revoke tips lose <newmsgid> XML; index visible tip recalls by (session, recalled_at).
    tip_time_targets: Dict[Tuple[str, int], List[int]] = {}
    for tid in visible_target_ids:
        rec = recalls_by_id.get(tid)
        if rec is None or not rec.content.strip():
            continue
        if rec.source == "tip" and rec.recalled_at > 0:
            tip_time_targets.setdefault((rec.session, rec.recalled_at), []).append(tid)
            if rec.chatroom_id and rec.chatroom_id != rec.session:
                tip_time_targets.setdefault((rec.chatroom_id, rec.recalled_at), []).append(tid)

    merged_server_ids: Set[int] = set()
    transferred_anchor_sids: Set[int] = set()
    result: List[Dict[str, Any]] = []

    # Pass 1: annotate or restore rows already present in messages, and drop redundant revoke tips.
    for raw_msg in messages:
        msg = dict(raw_msg)
        sid = _safe_int(msg.get("server_id"), 0)
        msg_type = _safe_int(msg.get("type"), 0)
        raw_content = str(msg.get("content") or "")
        tip_info = RecallArchive._parse_revoke_tip(raw_content)

        if sid > 0 and sid in recalls_by_id:
            rec = recalls_by_id[sid]
            merged_server_ids.add(sid)
            is_revoke_row = msg_type in (TYPE_SYSMSG, TYPE_REVOKE) or bool(tip_info["is_revoke"])
            if is_revoke_row and rec.content and rec.content.strip():
                eff_sender_wxid = str(msg.get("sender_wxid") or rec.sender_wxid or "")
                eff_sender = str(msg.get("sender") or rec.sender or eff_sender_wxid or "")
                inferred_type = infer_message_type(rec.content, sender_wxid=eff_sender_wxid or None)
                restored_text, compact_extras = _format_recalled_content(
                    rec.content, inferred_type, eff_sender_wxid, compact=compact
                )
                msg["recall_notice"] = raw_content
                msg["content"] = restored_text
                if compact_extras:
                    msg.update(compact_extras)
                msg["type"] = inferred_type
                msg["type_name"] = MSG_TYPE_NAMES.get(inferred_type, f"类型{inferred_type}")
                if not msg.get("sender") and eff_sender:
                    msg["sender"] = eff_sender
                if not msg.get("sender_wxid") and eff_sender_wxid:
                    msg["sender_wxid"] = eff_sender_wxid
                msg["recalled"] = True
                msg["recalled_at"] = rec.recalled_at
                msg["recall_source"] = rec.source
                msg["restored_from_recall"] = True
                if rec.media_path and not msg.get("media_path"):
                    msg["media_path"] = rec.media_path
            else:
                msg["recalled"] = True
                msg["recalled_at"] = rec.recalled_at
                msg["recall_source"] = rec.source
            result.append(msg)
            continue

        if (
            allow_tip_suppression
            and msg_type in (TYPE_SYSMSG, TYPE_REVOKE)
            and (msg_type == TYPE_REVOKE or bool(tip_info["is_revoke"]))
        ):
            target_id = tip_info.get("newmsgid")
            suppress_target: Optional[int] = None
            if (
                target_id
                and target_id in visible_target_ids
                and target_id in recalls_by_id
                and recalls_by_id[target_id].content.strip()
            ):
                suppress_target = target_id
            elif target_id is None:
                tip_ts = _safe_int(msg.get("create_time") or msg.get("ts"), 0)
                msg_sess = str(msg.get("session") or session or "")
                candidates = tip_time_targets.get((msg_sess, tip_ts)) if (msg_sess and tip_ts > 0) else None
                if candidates:
                    suppress_target = candidates.pop(0)

            if suppress_target is not None:
                if msg.get("is_anchor") is True:
                    transferred_anchor_sids.add(suppress_target)
                continue

        result.append(msg)

    # Pass 2: insert deleted messages from recall archive at their original timestamps.
    inserted_any = False
    for idx, rec in enumerate(scoped_recalls):
        if rec.server_id > 0 and rec.server_id in merged_server_ids:
            continue
        prepared = prepared_insertions.get(idx)
        if prepared is None:
            continue
        _, inferred_type, formatted_text, compact_extras = prepared
        orig_ts = rec.original_time
        is_grp = bool(rec.chatroom_id) or rec.session.lower().endswith(
            ("@chatroom", "@im.chatroom")
        )
        restored_msg: Dict[str, Any] = {
            "local_id": rec.seq,
            "server_id": rec.server_id,
            "session": rec.session,
            "is_group": is_grp,
            "type": inferred_type,
            "sub_type": 0,
            "type_name": MSG_TYPE_NAMES.get(inferred_type, f"类型{inferred_type}"),
            "create_time": orig_ts,
            "ts": orig_ts,
            "timestamp": orig_ts,
            "time": fmt_time(orig_ts),
            "sender": rec.sender or rec.sender_wxid,
            "sender_wxid": rec.sender_wxid or rec.sender,
            "content": formatted_text,
            "status": 0,
            "shard": "recall_archive",
            "recalled": True,
            "recalled_at": rec.recalled_at,
            "recall_source": rec.source,
            "restored_from_recall": True,
        }
        if compact_extras:
            restored_msg.update(compact_extras)
        if rec.media_path:
            restored_msg["media_path"] = rec.media_path
        if rec.server_id > 0 and rec.server_id in transferred_anchor_sids:
            restored_msg["is_anchor"] = True
        result.append(restored_msg)
        if rec.server_id > 0:
            merged_server_ids.add(rec.server_id)
        inserted_any = True

    if transferred_anchor_sids and not inserted_any:
        for msg in result:
            if _safe_int(msg.get("server_id"), 0) in transferred_anchor_sids:
                msg["is_anchor"] = True

    if inserted_any:
        if timeline_sort:
            result.sort(
                key=lambda m: (
                    _safe_int(m.get("create_time") or m.get("ts"), 0),
                    str(m.get("session") or ""),
                    _safe_int(m.get("local_id"), 0),
                    str(m.get("shard") or ""),
                ),
                reverse=(order == "desc"),
            )
        else:
            result.sort(
                key=lambda m: (
                    _safe_int(m.get("create_time") or m.get("ts"), 0),
                    _safe_int(m.get("local_id"), 0),
                    _safe_int(m.get("server_id"), 0),
                ),
                reverse=(order == "desc"),
            )

    return result
