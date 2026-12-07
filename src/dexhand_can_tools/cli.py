"""CLI for dexhand-can-protocol-tools (offline candump diagnostics & codec roundtrip)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .candump_diag import diagnose_candump_lines
from .protocol import FingerCommand, decode_finger_command, encode_finger_command


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Offline CAN 2.0 frame codec and SocketCAN candump diagnoser.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_diag = sub.add_parser("diagnose", help="Audit an offline SocketCAN candump log file.")
    p_diag.add_argument("--dump", type=Path, required=True)
    p_diag.add_argument("--max-gap-ms", type=float, default=100.0)
    p_diag.add_argument("--max-temp-c", type=float, default=75.0)
    p_diag.add_argument("--max-current-ma", type=float, default=2500.0)
    p_diag.add_argument("--strict", action="store_true", help="Exit 1 when any CAN anomaly or CRC fault is found")

    sub.add_parser("roundtrip-demo", help="Run a deterministic in-memory CAN command encode/decode CRC-8 check.")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "roundtrip-demo":
            cmd = FingerCommand(node_id=1, finger_index=0, target_pos_mdeg=45000, max_current_ma=1200, seq=7)
            frame = encode_finger_command(cmd)
            decoded = decode_finger_command(frame)
            print(json.dumps({"passed": decoded == cmd, "candump_frame": frame.to_candump_payload(), "node_id": decoded.node_id, "target_pos_mdeg": decoded.target_pos_mdeg}, indent=2))
            return 0 if decoded == cmd else 1

        lines = args.dump.read_text(encoding="utf-8").splitlines()
        rep = diagnose_candump_lines(
            lines,
            max_heartbeat_gap_ms=args.max_gap_ms,
            max_temp_c=args.max_temp_c,
            max_current_ma=args.max_current_ma,
        )
    except (ValueError, OverflowError, OSError, UnicodeDecodeError) as exc:
        print(json.dumps({"schema": "guma_dexhand_can_cli/1.0.0", "passed": False, "error": str(exc)}, indent=2))
        return 1

    print(json.dumps(rep, indent=2))
    if args.strict and not rep["passed"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
