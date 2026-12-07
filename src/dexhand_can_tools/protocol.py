"""Clean-room CAN 2.0A/2.0B frame codec and CRC-8 validator for generic multi-finger robotic hand telemetry.

Zero third-party NDA documentation or hardware driver dependencies: uses a transparent
open reference layout (8-byte payload with trailing CRC-8 polynomial 0x07).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

CMD_BASE_CAN_ID = 0x200
TELEMETRY_BASE_CAN_ID = 0x300
MAX_STD_ID = 0x7FF
MAX_EXT_ID = 0x1FFFFFFF


def _require_int_range(val: Any, name: str, lo: int, hi: int) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"{name} must be a strict integer, got {type(val).__name__}")
    if val < lo or val > hi:
        raise ValueError(f"{name}={val} outside allowed range [{lo}, {hi}]")
    return val


def crc8_smbus(data: bytes) -> int:
    """Compute standard CRC-8 (polynomial 0x07, init 0x00) over payload bytes."""
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


@dataclass(frozen=True)
class CanFrame:
    arbitration_id: int
    data: bytes
    is_extended_id: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.is_extended_id, bool):
            raise ValueError("is_extended_id must be a strict boolean")
        max_id = MAX_EXT_ID if self.is_extended_id else MAX_STD_ID
        _require_int_range(self.arbitration_id, "arbitration_id", 0, max_id)
        if not isinstance(self.data, (bytes, bytearray)):
            raise ValueError("CAN frame data must be bytes")
        if len(self.data) > 8:
            raise ValueError(f"CAN 2.0 DLC cannot exceed 8 bytes, got {len(self.data)}")

    @property
    def dlc(self) -> int:
        return len(self.data)

    def to_candump_payload(self) -> str:
        width = 8 if self.is_extended_id else 3
        return f"{self.arbitration_id:0{width}X}#{self.data.hex().upper()}"


@dataclass(frozen=True)
class FingerCommand:
    node_id: int
    finger_index: int
    target_pos_mdeg: int  # 0..90000 millidegrees (0..90 deg)
    max_current_ma: int   # 0..3000 mA
    seq: int              # 0..255


@dataclass(frozen=True)
class HandTelemetry:
    node_id: int
    finger_index: int
    position_mdeg: int
    current_ma: int
    temp_c: int
    seq: int


def encode_finger_command(cmd: FingerCommand) -> CanFrame:
    node = _require_int_range(cmd.node_id, "node_id", 0, 15)
    finger = _require_int_range(cmd.finger_index, "finger_index", 0, 5)
    pos = _require_int_range(cmd.target_pos_mdeg, "target_pos_mdeg", 0, 90000)
    cur = _require_int_range(cmd.max_current_ma, "max_current_ma", 0, 3000)
    seq = _require_int_range(cmd.seq, "seq", 0, 255)
    pos_scaled = pos // 2  # 0..45000 fits uint16
    body = bytes([
        finger,
        (pos_scaled >> 8) & 0xFF,
        pos_scaled & 0xFF,
        (cur >> 8) & 0xFF,
        cur & 0xFF,
        seq,
        0x00,
    ])
    return CanFrame(arbitration_id=CMD_BASE_CAN_ID + node, data=body + bytes([crc8_smbus(body)]))


def decode_finger_command(frame: CanFrame) -> FingerCommand:
    if frame.is_extended_id or not (CMD_BASE_CAN_ID <= frame.arbitration_id <= CMD_BASE_CAN_ID + 15):
        raise ValueError(f"Arbitration ID 0x{frame.arbitration_id:X} outside command range 0x200..0x20F")
    if frame.dlc != 8:
        raise ValueError(f"Expected 8-byte command frame, got DLC={frame.dlc}")
    if crc8_smbus(frame.data[:7]) != frame.data[7]:
        raise ValueError("CRC-8 mismatch on command frame")
    finger = _require_int_range(frame.data[0], "finger_index", 0, 5)
    pos_mdeg = ((frame.data[1] << 8) | frame.data[2]) * 2
    if pos_mdeg > 90000:
        raise ValueError(f"Decoded target_pos_mdeg={pos_mdeg} exceeds 90000")
    cur_ma = (frame.data[3] << 8) | frame.data[4]
    if cur_ma > 3000:
        raise ValueError(f"Decoded max_current_ma={cur_ma} exceeds 3000")
    return FingerCommand(
        node_id=frame.arbitration_id - CMD_BASE_CAN_ID,
        finger_index=finger,
        target_pos_mdeg=pos_mdeg,
        max_current_ma=cur_ma,
        seq=frame.data[5],
    )


def encode_hand_telemetry(tel: HandTelemetry) -> CanFrame:
    node = _require_int_range(tel.node_id, "node_id", 0, 15)
    finger = _require_int_range(tel.finger_index, "finger_index", 0, 5)
    pos = _require_int_range(tel.position_mdeg, "position_mdeg", 0, 90000)
    cur = _require_int_range(tel.current_ma, "current_ma", 0, 5000)
    temp = _require_int_range(tel.temp_c, "temp_c", -40, 150)
    seq = _require_int_range(tel.seq, "seq", 0, 255)
    pos_scaled = pos // 2
    body = bytes([
        finger,
        (pos_scaled >> 8) & 0xFF,
        pos_scaled & 0xFF,
        (cur >> 8) & 0xFF,
        cur & 0xFF,
        (temp + 40) & 0xFF,
        seq,
    ])
    return CanFrame(arbitration_id=TELEMETRY_BASE_CAN_ID + node, data=body + bytes([crc8_smbus(body)]))


def decode_hand_telemetry(frame: CanFrame) -> HandTelemetry:
    if frame.is_extended_id or not (TELEMETRY_BASE_CAN_ID <= frame.arbitration_id <= TELEMETRY_BASE_CAN_ID + 15):
        raise ValueError(f"Arbitration ID 0x{frame.arbitration_id:X} outside telemetry range 0x300..0x30F")
    if frame.dlc != 8:
        raise ValueError(f"Expected 8-byte telemetry frame, got DLC={frame.dlc}")
    if crc8_smbus(frame.data[:7]) != frame.data[7]:
        raise ValueError("CRC-8 mismatch on telemetry frame")
    finger = _require_int_range(frame.data[0], "finger_index", 0, 5)
    pos_mdeg = ((frame.data[1] << 8) | frame.data[2]) * 2
    cur_ma = (frame.data[3] << 8) | frame.data[4]
    temp_c = int(frame.data[5]) - 40
    return HandTelemetry(
        node_id=frame.arbitration_id - TELEMETRY_BASE_CAN_ID,
        finger_index=finger,
        position_mdeg=pos_mdeg,
        current_ma=cur_ma,
        temp_c=temp_c,
        seq=frame.data[6],
    )
