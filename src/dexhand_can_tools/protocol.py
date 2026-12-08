"""Clean-room CAN 2.0A/2.0B frame codec, CRC-8 validator, and Linux SocketCAN binary struct packer.

Zero third-party NDA documentation or hardware driver dependencies: uses a transparent
open reference layout (8-byte payload with trailing CRC-8 polynomial 0x07) and standard
Linux SocketCAN 16-byte `struct can_frame` binary layout (`=IB3x8s`).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any

CMD_BASE_CAN_ID = 0x200
TELEMETRY_BASE_CAN_ID = 0x300
MAX_STD_ID = 0x7FF
MAX_EXT_ID = 0x1FFFFFFF

# Linux <linux/can.h> classic CAN 2.0 flags & 16-byte struct can_frame (can_id, len, __pad, __res0, len8_dlc, data[8])
CAN_EFF_FLAG = 0x80000000
CAN_RTR_FLAG = 0x40000000
CAN_ERR_FLAG = 0x20000000
CAN_SFF_MASK = 0x000007FF
CAN_EFF_MASK = 0x1FFFFFFF
SOCKETCAN_FRAME_FMT = "=IBBBB8s"
SOCKETCAN_FRAME_SIZE = struct.calcsize(SOCKETCAN_FRAME_FMT)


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


def pack_socketcan_frame(frame: CanFrame) -> bytes:
    """Pack a CanFrame into a Linux SocketCAN 16-byte `struct can_frame` (`=IBBBB8s`)."""
    can_id = (frame.arbitration_id | CAN_EFF_FLAG) if frame.is_extended_id else frame.arbitration_id
    padded = bytes(frame.data).ljust(8, b"\x00")
    return struct.pack(SOCKETCAN_FRAME_FMT, can_id, frame.dlc, 0, 0, 0, padded)


def unpack_socketcan_frame(raw: bytes) -> CanFrame:
    """Unpack a Linux SocketCAN 16-byte `struct can_frame` into a validated CanFrame (rejects RTR/ERR/DLC>8/len8_dlc>8)."""
    if not isinstance(raw, (bytes, bytearray, memoryview)) or len(raw) != SOCKETCAN_FRAME_SIZE:
        raise ValueError(f"Expected {SOCKETCAN_FRAME_SIZE}-byte SocketCAN frame, got {len(raw) if isinstance(raw, (bytes, bytearray, memoryview)) else type(raw).__name__}")
    raw_id, dlc, _pad, _res0, len8_dlc, data8 = struct.unpack(SOCKETCAN_FRAME_FMT, raw)
    if raw_id & CAN_ERR_FLAG:
        raise ValueError(f"SocketCAN error frame received (raw_id=0x{raw_id:08X})")
    if raw_id & CAN_RTR_FLAG:
        raise ValueError(f"SocketCAN RTR remote frame unsupported (raw_id=0x{raw_id:08X})")
    if dlc > 8 or (len8_dlc > 8):
        raise ValueError(f"SocketCAN frame DLC/len8_dlc ({dlc}/{len8_dlc}) exceeds CAN 2.0 maximum 8")
    is_ext = bool(raw_id & CAN_EFF_FLAG)
    arb_id = (raw_id & CAN_EFF_MASK) if is_ext else (raw_id & CAN_SFF_MASK)
    return CanFrame(arbitration_id=arb_id, data=bytes(data8[:dlc]), is_extended_id=is_ext)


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
    pos_mdeg = _require_int_range(((frame.data[1] << 8) | frame.data[2]) * 2, "position_mdeg", 0, 90000)
    cur_ma = _require_int_range((frame.data[3] << 8) | frame.data[4], "current_ma", 0, 5000)
    temp_c = _require_int_range(int(frame.data[5]) - 40, "temp_c", -40, 150)
    return HandTelemetry(
        node_id=frame.arbitration_id - TELEMETRY_BASE_CAN_ID,
        finger_index=finger,
        position_mdeg=pos_mdeg,
        current_ma=cur_ma,
        temp_c=temp_c,
        seq=frame.data[6],
    )
