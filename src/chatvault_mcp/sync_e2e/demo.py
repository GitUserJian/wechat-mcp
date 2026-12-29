# Copyright (C) 2026 chatvault-mcp contributors
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License, version 3 or later.

"""Exercise the signed delta engine with disposable synthetic devices."""

from __future__ import annotations

from pathlib import Path
import secrets

from chatvault_mcp.sync_e2e.crypto import DeviceIdentity, StateError
from chatvault_mcp.sync_e2e.engine import SyncEngine
from chatvault_mcp.sync_e2e.relay import FileRelay


def _verify(condition: bool) -> None:
    if not condition:
        raise StateError("Unexpected demo state")


def run_demo(root: Path) -> dict[str, int | bool]:
    """Use an empty private temporary directory. Return only verified counts and flags."""
    relay = FileRelay(root / "relay")
    a = SyncEngine.create(root / "a", relay, secrets.token_urlsafe())
    identity = DeviceIdentity.generate()
    ticket = a.invite_device(identity.public_identity)
    b = SyncEngine.join(root / "b", relay, identity, ticket, secrets.token_urlsafe())
    a.pull(strict=True)
    _verify(a.devices() == b.devices() and len(a.devices()) == 2 and not b.quarantine_log())

    # Each device applies its own changes first, so they merge in opposite orders.
    for device, watermark, value, phase in ((a, 2, 1, "staged"), (b, 1, 2, "sent")):
        device.set_watermark("session", watermark)
        device.set_kv("setting", value)
        device.set_receipt("operation", {"state": phase})

    before = b.cursor
    a.push()
    received_b = b.pull(strict=True)
    _verify(received_b.applied == 3 and b.outbox_count == 3)

    # Stop halfway through the exchange. Reopen B and redeliver A's batch backwards.
    relay = FileRelay(root / "relay")
    b = SyncEngine.open(root / "b", relay, recovery_key=b.recovery_key)
    for record in reversed(relay.fetch("envelopes", before)):
        relay.append("envelopes", record.payload)
    replay = b.pull(strict=True)
    _verify(replay.applied == 0 and replay.duplicates == 3)
    recovered = b.push()
    received_a = a.pull(strict=True)
    _verify(recovered == received_a.applied == 3)

    winner = 1 if a.device_id > b.device_id else 2
    _verify(a.kv() == b.kv() == {"setting": winner})
    _verify(a.watermarks() == b.watermarks() == {"session": 2})
    _verify(a.receipts() == b.receipts() == {"operation": {"state": "sent"}})

    a.revoke_device(b.device_id)
    _verify(a.revoked_devices() == {b.device_id} and a.active_epoch == 1)
    a.set_watermark("session", 3)
    a.push()
    blocked = b.pull(strict=True)
    _verify(blocked.deferred == 2 and blocked.applied == 0 and b.watermarks() == {"session": 2})
    b.set_watermark("session", 4)
    b.push()
    rejected = a.pull(strict=True)
    _verify(rejected.ignored_revoked == 1 and a.watermarks() == {"session": 3})
    return {
        "devices": len(a.devices()),
        "applied_a": received_a.applied,
        "applied_b": received_b.applied,
        "recovered_outbox": recovered,
        "replay_duplicates": replay.duplicates,
        "converged_before_revocation": True,
        "receipt_verified": True,
        "deferred_on_revoked": blocked.deferred,
        "ignored_revoked": rejected.ignored_revoked,
    }
