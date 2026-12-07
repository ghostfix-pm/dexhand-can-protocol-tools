"""Offline SocketCAN candump parser and heartbeat/over-temp/over-current anomaly diagnoser."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Sequence, Tuple

from .protocol import CanFrame, TELEMETRY_BASE_CAN_ID, decode_hand_telemetry

CANDUMP_LINE_RE = re.compile(
    r"^\s*\((\d+(?:\.\d+)?)\)\s+([A-Za-z0-9_.:-]+)\s+([0-9A-Fa-f]{3}|[0-9A-Fa-f]{8})#([0-9A-Fa-f]{0,16})\s*$"
)


def _require_pos_finite(val: Any, name: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} must be a finite positive number, got {val!r}")
    try:
        f = float(val)
    except (OverflowError, ValueError, TypeError) as exc:
        raise ValueError(f"{name} must be a finite positive number, got {val!r}") from exc
    if not math.isfinite(f) or f <= 0.0:
        raise ValueError(f"{name} must be a finite positive number, got {val!r}")
    return f


def parse_candump_line(line: str) -> Tuple[float, str, CanFrame]:
    m = CANDUMP_LINE_RE.match(line)
    if not m:
        raise ValueError("Line does not match SocketCAN candump format '(ts) iface ID#HEX'")
    ts = float(m.group(1))
    if not math.isfinite(ts):
        raise ValueError("Non-finite timestamp in candump line")
    iface = m.group(2)
    id_hex = m.group(3)
    data_hex = m.group(4)
    if len(data_hex) % 2 != 0:
        raise ValueError("Odd-length hex payload in candump line")
    frame = CanFrame(
        arbitration_id=int(id_hex, 16),
        data=bytes.fromhex(data_hex),
        is_extended_id=(len(id_hex) == 8),
    )
    return ts, iface, frame


def diagnose_candump_lines(
    lines: Sequence[str],
    max_heartbeat_gap_ms: float = 100.0,
    max_temp_c: float = 75.0,
    max_current_ma: float = 2500.0,
) -> Dict[str, Any]:
    """Audit offline SocketCAN candump lines for CRC, heartbeat timeout, over-temp, and over-current faults."""
    gap_ms_cap = _require_pos_finite(max_heartbeat_gap_ms, "max_heartbeat_gap_ms")
    temp_cap = _require_pos_finite(max_temp_c, "max_temp_c")
    cur_cap = _require_pos_finite(max_current_ma, "max_current_ma")

    if not isinstance(lines, (list, tuple)):
        raise ValueError("lines must be a sequence of strings")

    faults: List[Dict[str, Any]] = []
    parsed_frames = 0
    telemetry_frames = 0
    last_ts_by_node: Dict[int, float] = {}
    peak_temp_c = -999
    peak_current_ma = 0

    for lineno, raw in enumerate(lines, 1):
        if not isinstance(raw, str):
            faults.append({"line": lineno, "code": "MALFORMED_LINE", "detail": "Non-string entry in candump input"})
            continue
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        try:
            ts, _iface, frame = parse_candump_line(stripped)
        except ValueError as exc:
            faults.append({"line": lineno, "code": "MALFORMED_FRAME", "detail": str(exc)})
            continue
        parsed_frames += 1

        if (not frame.is_extended_id) and (TELEMETRY_BASE_CAN_ID <= frame.arbitration_id <= TELEMETRY_BASE_CAN_ID + 15):
            try:
                tel = decode_hand_telemetry(frame)
            except ValueError as exc:
                faults.append({"line": lineno, "code": "CRC_OR_DECODE_FAULT", "detail": str(exc)})
                continue
            telemetry_frames += 1
            peak_temp_c = max(peak_temp_c, tel.temp_c)
            peak_current_ma = max(peak_current_ma, tel.current_ma)

            prev_ts = last_ts_by_node.get(tel.node_id)
            if prev_ts is not None:
                gap_ms = (ts - prev_ts) * 1000.0
                if gap_ms < 0.0:
                    faults.append({"line": lineno, "code": "NON_MONOTONIC_TS", "detail": f"Node {tel.node_id} timestamp went backwards ({gap_ms:.2f} ms)"})
                elif gap_ms > gap_ms_cap:
                    faults.append({"line": lineno, "code": "HEARTBEAT_GAP", "detail": f"Node {tel.node_id} gap {gap_ms:.1f} ms exceeds {gap_ms_cap:.1f} ms"})
            last_ts_by_node[tel.node_id] = ts

            if tel.temp_c >= temp_cap:
                faults.append({"line": lineno, "code": "OVER_TEMP", "detail": f"Node {tel.node_id} finger {tel.finger_index} temp {tel.temp_c} C >= {temp_cap:.1f} C"})
            if tel.current_ma >= cur_cap:
                faults.append({"line": lineno, "code": "OVER_CURRENT", "detail": f"Node {tel.node_id} finger {tel.finger_index} current {tel.current_ma} mA >= {cur_cap:.1f} mA"})

    if parsed_frames == 0:
        faults.append({"line": 0, "code": "EMPTY_CAPTURE", "detail": "No valid CAN frames found in capture"})
    elif telemetry_frames == 0:
        faults.append({"line": 0, "code": "NO_TELEMETRY_FRAMES", "detail": "Capture contained valid CAN frames but zero hand telemetry frames (0x300..0x30F)"})

    return {
        "schema": "guma_dexhand_can_diag/1.0.0",
        "passed": len(faults) == 0,
        "parsed_frames": parsed_frames,
        "telemetry_frames": telemetry_frames,
        "peak_temp_c": peak_temp_c if telemetry_frames > 0 else None,
        "peak_current_ma": peak_current_ma if telemetry_frames > 0 else None,
        "fault_count": len(faults),
        "faults": faults,
    }
