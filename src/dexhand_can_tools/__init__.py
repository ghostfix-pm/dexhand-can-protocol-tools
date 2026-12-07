"""Pure-stdlib CAN 2.0 frame codec and offline SocketCAN diagnostic toolkit for multi-finger robotic hands."""

from .protocol import (
    CanFrame,
    FingerCommand,
    HandTelemetry,
    crc8_smbus,
    encode_finger_command,
    decode_finger_command,
    encode_hand_telemetry,
    decode_hand_telemetry,
)
from .candump_diag import parse_candump_line, diagnose_candump_lines

__all__ = [
    "CanFrame",
    "FingerCommand",
    "HandTelemetry",
    "crc8_smbus",
    "encode_finger_command",
    "decode_finger_command",
    "encode_hand_telemetry",
    "decode_hand_telemetry",
    "parse_candump_line",
    "diagnose_candump_lines",
]
