"""Bolt state from a device-list record, shared by the lock and its read-only twin."""


def lock_state(device):
    """Return (available, is_locked) for one device-list record.

    An offline lock's openStatus is stale, so it is reported unavailable.
    openStatus: 1 = locked, 2 = unlocked; anything else is unknown (None), never "unlocked".
    """
    available = device.get("online") not in (0, "0")
    return available, {"1": True, "2": False}.get(str(device.get("openStatus")))
