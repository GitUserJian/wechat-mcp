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

"""Declarative MCP tool annotations and server workflow instructions."""
from __future__ import annotations

from mcp.types import ToolAnnotations

READ_ONLY_LOCAL = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)

LOCAL_STATE_IDEMPOTENT = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)

LOCAL_JOB_ACTION = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=False,
    openWorldHint=False,
)

EXTERNAL_ACTION = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=False,
    openWorldHint=True,
)

CORE_SERVER_INSTRUCTIONS = (
    "ChatVault MCP provides local-first read, search, media derivation, and guarded outbound tools.\n"
    "1. Resolve ambiguous contact or group names with `wechat_core_resolve_session` first and pass the returned `session` ID to downstream tools.\n"
    "2. Triage new activity with `wechat_core_unread` or `wechat_core_timeline`, and run cross-chat lookups with `wechat_core_search_all` (`include_index=True` or `semantic=True` includes Favorites, OCR, and voice transcripts).\n"
    "3. Prefer `latest=True`, `compact=True`, `max_chars`, and `cursor` pagination (`next_cursor`) to keep payloads concise.\n"
    "4. Respect privacy hide-lists (`excluded=True`) and use `redact=True` when sharing timeline or imported archive snippets externally.\n"
    "5. For outbound messaging, prefer `draft_only=True` unless the user explicitly authorized sending. Reuse the original `idempotency_key` with `wechat_core_operation_get` and `wechat_core_reconcile`, and never auto-replay `submitted` or `unknown` outcomes."
)

CONNECTION_SERVER_INSTRUCTIONS = (
    "Scoped read-only ChatVault MCP surface bound to one explicitly granted local connection profile.\n"
    "1. Check `wechat_core_health` and `wechat_core_instances` for active grants, snapshot state, and diagnostics.\n"
    "2. Resolve names with `wechat_core_resolve_session` and obtain exact conversation routes with `wechat_core_resolve_instance` before reading or tailing events; a fresh login or grant change invalidates handles.\n"
    "3. Prefer `latest=True`, `compact=True`, and `cursor` pagination on `wechat_core_messages` and `wechat_core_search`, and persist `next_cursor` from `wechat_core_events` (recover explicitly if `gap=True`).\n"
    "4. `wechat_core_media_status` only verifies local availability under a separate media grant; remote downloads and outbound sends are unavailable on this surface."
)

TOOL_ANNOTATIONS: dict[str, ToolAnnotations] = {
    # 38 Core tools (server.py)
    "wechat_core_health": READ_ONLY_LOCAL,
    "wechat_core_sessions": READ_ONLY_LOCAL,
    "wechat_core_stats": READ_ONLY_LOCAL,
    "wechat_core_sync_history": LOCAL_STATE_IDEMPOTENT,
    "wechat_core_contacts": READ_ONLY_LOCAL,
    "wechat_core_group_members": READ_ONLY_LOCAL,
    "wechat_core_resolve_session": READ_ONLY_LOCAL,
    "wechat_core_messages": READ_ONLY_LOCAL,
    "wechat_core_context": READ_ONLY_LOCAL,
    "wechat_core_unread": READ_ONLY_LOCAL,
    "wechat_core_dossier": READ_ONLY_LOCAL,
    "wechat_core_favorites": READ_ONLY_LOCAL,
    "wechat_core_timeline": READ_ONLY_LOCAL,
    "wechat_core_recalls": READ_ONLY_LOCAL,
    "wechat_core_recall_stats": READ_ONLY_LOCAL,
    "wechat_core_search": READ_ONLY_LOCAL,
    "wechat_core_search_all": READ_ONLY_LOCAL,
    "wechat_core_import_zip": LOCAL_STATE_IDEMPOTENT,
    "wechat_core_imported_search": READ_ONLY_LOCAL,
    "wechat_core_moments": READ_ONLY_LOCAL,
    "wechat_core_moments_search": READ_ONLY_LOCAL,
    "wechat_core_moments_image_export": LOCAL_STATE_IDEMPOTENT,
    "wechat_core_moments_cache_export": LOCAL_STATE_IDEMPOTENT,
    "wechat_core_refresh": LOCAL_STATE_IDEMPOTENT,
    "wechat_core_events": READ_ONLY_LOCAL,
    "wechat_core_media_status": READ_ONLY_LOCAL,
    "wechat_core_media_inbox": READ_ONLY_LOCAL,
    "wechat_core_download_original": EXTERNAL_ACTION,
    "wechat_core_media_operation": READ_ONLY_LOCAL,
    "wechat_core_media_retention": READ_ONLY_LOCAL,
    "wechat_core_media_export": LOCAL_STATE_IDEMPOTENT,
    "wechat_core_audio_derive": LOCAL_STATE_IDEMPOTENT,
    "wechat_core_image_derive": LOCAL_STATE_IDEMPOTENT,
    "wechat_core_send_text": EXTERNAL_ACTION,
    "wechat_core_reply_quote": EXTERNAL_ACTION,
    "wechat_core_operation_get": READ_ONLY_LOCAL,
    "wechat_core_reconcile": LOCAL_STATE_IDEMPOTENT,
    "wechat_core_queue_control": LOCAL_STATE_IDEMPOTENT,
    # 10 Legacy alias tools (server.py)
    "wechat_stats": READ_ONLY_LOCAL,
    "wechat_chats": READ_ONLY_LOCAL,
    "wechat_messages": READ_ONLY_LOCAL,
    "wechat_search": READ_ONLY_LOCAL,
    "wechat_contacts": READ_ONLY_LOCAL,
    "wechat_sync": LOCAL_STATE_IDEMPOTENT,
    "wechat_moments": READ_ONLY_LOCAL,
    "wechat_moments_search": READ_ONLY_LOCAL,
    "wechat_moments_image_export": LOCAL_STATE_IDEMPOTENT,
    "wechat_moments_cache_export": LOCAL_STATE_IDEMPOTENT,
    # Additional scoped connection tools (connection.py)
    "wechat_core_instances": READ_ONLY_LOCAL,
    "wechat_core_resolve_instance": READ_ONLY_LOCAL,
    "wechat_core_message_count": READ_ONLY_LOCAL,
    # 10 Media job tools (media_jobs.py)
    "wechat_media_search": READ_ONLY_LOCAL,
    "wechat_media_info": READ_ONLY_LOCAL,
    "wechat_media_stickers": READ_ONLY_LOCAL,
    "wechat_media_sticker_preview": READ_ONLY_LOCAL,
    "wechat_media_scan": LOCAL_JOB_ACTION,
    "wechat_media_job_start": LOCAL_JOB_ACTION,
    "wechat_media_job_run": LOCAL_JOB_ACTION,
    "wechat_media_job_get": READ_ONLY_LOCAL,
    "wechat_media_job_cancel": LOCAL_STATE_IDEMPOTENT,
    "wechat_media_job_read": READ_ONLY_LOCAL,
    # 5 Sandbox action tools (sandbox.py)
    "wechat_sandbox_state": READ_ONLY_LOCAL,
    "wechat_sandbox_preview": LOCAL_STATE_IDEMPOTENT,
    "wechat_sandbox_simulate": LOCAL_STATE_IDEMPOTENT,
    "wechat_sandbox_operation_get": READ_ONLY_LOCAL,
    "wechat_sandbox_reconcile": LOCAL_STATE_IDEMPOTENT,
    # 8 Desktop read tools (desktop.py)
    "wechat_desktop_status": READ_ONLY_LOCAL,
    "wechat_desktop_evaluate": READ_ONLY_LOCAL,
    "wechat_desktop_decisions": READ_ONLY_LOCAL,
    "wechat_desktop_recalls": READ_ONLY_LOCAL,
    "wechat_desktop_payments": READ_ONLY_LOCAL,
    "wechat_desktop_notices": READ_ONLY_LOCAL,
    "wechat_desktop_receipt": READ_ONLY_LOCAL,
    "wechat_desktop_route": READ_ONLY_LOCAL,
    # 18 Social tools (social.py)
    "wechat_social_search": READ_ONLY_LOCAL,
    "wechat_social_profile": READ_ONLY_LOCAL,
    "wechat_social_tags": READ_ONLY_LOCAL,
    "wechat_social_group": READ_ONLY_LOCAL,
    "wechat_social_shared": READ_ONLY_LOCAL,
    "wechat_social_timeline": READ_ONLY_LOCAL,
    "wechat_social_post": READ_ONLY_LOCAL,
    "wechat_social_favorites": READ_ONLY_LOCAL,
    "wechat_social_note": READ_ONLY_LOCAL,
    "wechat_social_attachment": READ_ONLY_LOCAL,
    "wechat_social_archive": READ_ONLY_LOCAL,
    "wechat_social_archive_read": READ_ONLY_LOCAL,
    "wechat_social_requests": READ_ONLY_LOCAL,
    "wechat_social_group_code": READ_ONLY_LOCAL,
    "wechat_social_assets": READ_ONLY_LOCAL,
    "wechat_social_preview": LOCAL_STATE_IDEMPOTENT,
    "wechat_social_simulate": LOCAL_STATE_IDEMPOTENT,
    "wechat_social_operation_get": LOCAL_STATE_IDEMPOTENT,
}


def tool_annotation_for(name: str) -> ToolAnnotations:
    """Return the declared ToolAnnotations for an MCP tool or raise KeyError."""
    if name not in TOOL_ANNOTATIONS:
        raise KeyError(f"Unregistered MCP tool annotation: {name}")
    return TOOL_ANNOTATIONS[name]
