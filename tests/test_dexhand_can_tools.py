import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dexhand_can_tools.candump_diag import diagnose_candump_lines, parse_candump_line
from dexhand_can_tools.cli import main as cli_main
from dexhand_can_tools.protocol import (
    CanFrame,
    FingerCommand,
    HandTelemetry,
    crc8_smbus,
    decode_finger_command,
    decode_hand_telemetry,
    encode_finger_command,
    encode_hand_telemetry,
)

DUMP_PATH = Path(__file__).resolve().parents[1] / "examples" / "synthetic_hand_candump.log"


class TestDexhandCanTools(unittest.TestCase):
    def test_01_command_frame_encode_decode_roundtrip(self):
        cmd = FingerCommand(node_id=2, finger_index=3, target_pos_mdeg=60000, max_current_ma=1500, seq=42)
        frame = encode_finger_command(cmd)
        self.assertEqual(frame.arbitration_id, 0x202)
        self.assertEqual(frame.dlc, 8)
        self.assertEqual(decode_finger_command(frame), cmd)

    def test_02_telemetry_frame_encode_decode_roundtrip(self):
        tel = HandTelemetry(node_id=1, finger_index=4, position_mdeg=32000, current_ma=850, temp_c=42, seq=9)
        frame = encode_hand_telemetry(tel)
        self.assertEqual(frame.arbitration_id, 0x301)
        self.assertEqual(decode_hand_telemetry(frame), tel)

    def test_03_crc8_corruption_rejected_fail_closed(self):
        frame = encode_finger_command(FingerCommand(1, 0, 20000, 900, 1))
        corrupt = CanFrame(frame.arbitration_id, frame.data[:-1] + bytes([frame.data[-1] ^ 0xFF]))
        with self.assertRaises(ValueError):
            decode_finger_command(corrupt)

    def test_04_extended_29bit_can_frame_supported_and_bounded(self):
        f = CanFrame(0x18FF50E5, b"\x01\x02\x03\x04", is_extended_id=True)
        self.assertEqual(f.to_candump_payload(), "18FF50E5#01020304")
        with self.assertRaises(ValueError):
            CanFrame(0x800, b"\x01", is_extended_id=False)

    def test_05_rejects_dlc_gt_8_and_bool_as_int(self):
        with self.assertRaises(ValueError):
            CanFrame(0x201, b"\x00" * 9)
        with self.assertRaises(ValueError):
            CanFrame(True, b"\x00")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            encode_finger_command(FingerCommand(True, 0, 1000, 500, 1))  # type: ignore[arg-type]

    def test_06_out_of_range_finger_pos_and_current_rejected(self):
        with self.assertRaises(ValueError):
            encode_finger_command(FingerCommand(0, 9, 1000, 500, 1))
        with self.assertRaises(ValueError):
            encode_finger_command(FingerCommand(0, 0, 95000, 500, 1))
        with self.assertRaises(ValueError):
            encode_finger_command(FingerCommand(0, 0, 1000, 4500, 1))

    def test_07_synthetic_candump_fixture_passes_cleanly(self):
        lines = DUMP_PATH.read_text(encoding="utf-8").splitlines()
        rep = diagnose_candump_lines(lines)
        self.assertTrue(rep["passed"], rep)
        self.assertEqual(rep["telemetry_frames"], 6)
        self.assertEqual(rep["fault_count"], 0)

    def test_08_diagnoser_catches_heartbeat_gap(self):
        f1 = encode_hand_telemetry(HandTelemetry(1, 0, 10000, 500, 40, 1)).to_candump_payload()
        f2 = encode_hand_telemetry(HandTelemetry(1, 0, 10000, 500, 40, 2)).to_candump_payload()
        rep = diagnose_candump_lines([f"(1.000000) vcan0 {f1}", f"(1.350000) vcan0 {f2}"], max_heartbeat_gap_ms=100.0)
        self.assertFalse(rep["passed"])
        self.assertTrue(any(f["code"] == "HEARTBEAT_GAP" for f in rep["faults"]))

    def test_09_diagnoser_catches_over_temp_and_over_current(self):
        f_hot = encode_hand_telemetry(HandTelemetry(1, 2, 10000, 2900, 82, 1)).to_candump_payload()
        rep = diagnose_candump_lines([f"(1.000000) vcan0 {f_hot}"])
        self.assertFalse(rep["passed"])
        codes = {f["code"] for f in rep["faults"]}
        self.assertIn("OVER_TEMP", codes)
        self.assertIn("OVER_CURRENT", codes)

    def test_10_diagnoser_catches_crc_fault_in_candump(self):
        f = encode_hand_telemetry(HandTelemetry(1, 0, 10000, 500, 40, 1))
        bad = CanFrame(f.arbitration_id, f.data[:-1] + bytes([f.data[-1] ^ 0x01])).to_candump_payload()
        rep = diagnose_candump_lines([f"(1.000000) vcan0 {bad}"])
        self.assertFalse(rep["passed"])
        self.assertTrue(any(x["code"] == "CRC_OR_DECODE_FAULT" for x in rep["faults"]))

    def test_11_diagnoser_catches_non_monotonic_timestamp(self):
        f1 = encode_hand_telemetry(HandTelemetry(1, 0, 10000, 500, 40, 1)).to_candump_payload()
        rep = diagnose_candump_lines([f"(2.000000) vcan0 {f1}", f"(1.500000) vcan0 {f1}"])
        self.assertFalse(rep["passed"])
        self.assertTrue(any(x["code"] == "NON_MONOTONIC_TS" for x in rep["faults"]))

    def test_12_diagnoser_catches_malformed_and_empty_captures(self):
        rep_bad = diagnose_candump_lines(["garbage line"])
        self.assertFalse(rep_bad["passed"])
        self.assertTrue(any(x["code"] == "MALFORMED_FRAME" for x in rep_bad["faults"]))
        rep_empty = diagnose_candump_lines(["# comment only"])
        self.assertFalse(rep_empty["passed"])
        self.assertTrue(any(x["code"] == "EMPTY_CAPTURE" for x in rep_empty["faults"]))

    def test_13_rejects_nan_and_negative_thresholds(self):
        with self.assertRaises(ValueError):
            diagnose_candump_lines([], max_temp_c=math.nan)
        with self.assertRaises(ValueError):
            diagnose_candump_lines([], max_heartbeat_gap_ms=-5.0)
        with self.assertRaises(ValueError):
            diagnose_candump_lines([], max_current_ma=True)  # type: ignore[arg-type]

    def test_14_parse_candump_odd_hex_rejected(self):
        with self.assertRaises(ValueError):
            parse_candump_line("(1.0) vcan0 301#ABC")

    def test_15_crc8_smbus_known_vector(self):
        self.assertEqual(crc8_smbus(b"123456789"), 0xF4)

    def test_16_cli_roundtrip_and_diagnose_strict_pass(self):
        self.assertEqual(cli_main(["roundtrip-demo"]), 0)
        self.assertEqual(cli_main(["diagnose", "--dump", str(DUMP_PATH), "--strict"]), 0)

    def test_17_cli_diagnose_strict_exits_1_on_fault(self):
        f_hot = encode_hand_telemetry(HandTelemetry(1, 0, 10000, 3100, 85, 1)).to_candump_payload()
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "hot.log"
            fp.write_text(f"(1.000000) vcan0 {f_hot}\n", encoding="utf-8")
            self.assertEqual(cli_main(["diagnose", "--dump", str(fp)]), 0)
            self.assertEqual(cli_main(["diagnose", "--dump", str(fp), "--strict"]), 1)

    def test_18_cli_invalid_threshold_returns_structured_json_exit_1(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main(["diagnose", "--dump", str(DUMP_PATH), "--max-temp-c", "-10", "--strict"])
        self.assertEqual(rc, 1)
        payload = json.loads(buf.getvalue())
        self.assertFalse(payload["passed"])
        self.assertIn("max_temp_c", payload["error"])

    def test_19_unrelated_can_traffic_with_zero_telemetry_fails_strict(self):
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "unrelated.log"
            fp.write_text("(1.000000) vcan0 123#01020304\n(1.020000) vcan0 124#AABBCCDD\n", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli_main(["diagnose", "--dump", str(fp), "--strict"])
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertFalse(payload["passed"])
            self.assertEqual(payload["telemetry_frames"], 0)
            self.assertTrue(any(f["code"] == "NO_TELEMETRY_FRAMES" for f in payload["faults"]))

    def test_20_huge_int_threshold_raises_value_error_not_overflow(self):
        with self.assertRaises(ValueError):
            diagnose_candump_lines([], max_temp_c=10 ** 400)


if __name__ == "__main__":
    unittest.main()
