"""Time-ordered UUIDs (version 7, RFC 9562).

Python 3.13 has no uuid.uuid7 (it arrives in 3.14). Time-ordered keys keep B-tree
indexes append-mostly, which matters for the large attendance and punch tables.
"""

import os
import time
import uuid


def uuid7() -> uuid.UUID:
    unix_ms = time.time_ns() // 1_000_000
    raw = bytearray(unix_ms.to_bytes(6, "big") + os.urandom(10))
    raw[6] = (raw[6] & 0x0F) | 0x70  # version 7
    raw[8] = (raw[8] & 0x3F) | 0x80  # RFC 4122 variant
    return uuid.UUID(bytes=bytes(raw))
