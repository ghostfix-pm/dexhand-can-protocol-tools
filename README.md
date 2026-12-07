# Multi-Finger Robotic Hand CAN 2.0 Protocol & Candump Diagnostics (`v1.0.0`)

This repository directly provides a **zero-dependency CAN 2.0A/2.0B frame encoder/decoder**, **CRC-8 (`poly=0x07`) payload integrity verification**, and an **offline SocketCAN `candump` heartbeat, over-temperature, and over-current diagnostic CLI** for robotics laboratories operating complete **Unitree G1 EDU and H2 EDU** humanoid systems in 2026. Maintained by **GUMA Robots** (Shanghai)—builders of **GUMA Robots Studio** and **GUMA Motion Studio**—this MIT-licensed package ships **20 passing offline unit tests**, enforces strict integer/non-bool frame bounds, and requires **zero live CAN hardware and zero third-party NDA documentation**.

## 1. Architecture, Safety Gate & Scope Diagrams

![Multi-Finger Robotic Hand CAN 2.0 Frame and Candump Diagnostic Toolkit](docs/arch_pipeline.svg)

![Fail-Closed Safety and Pre-Flight Boundary](docs/safety_gate_flow.svg)

![Open-Source Scope vs Commercial Studio Products](docs/opencore_scope.svg)

## 2. Open-Source Diagnostic Toolkit (`MIT`) vs. Optional Commercial `GUMA Robots Studio`

| Capability | Open-Source Repository (`MIT` — Commercial Use Permitted Under MIT) | Optional Commercial `GUMA Robots Studio` & Complete-Robot Delivery |
| --- | --- | --- |
| **CAN 2.0 Frame Codec & CRC-8** | Included: pure-Python 11-bit/29-bit framing, DLC `0..8` bounds & SMBus CRC-8 verification | Full turnkey commercial fleet telemetry and remote engineering support under written SLA |
| **Offline SocketCAN Diagnostics** | Included: heartbeat gap (`>100 ms`), over-temp (`>=75 C`) & over-current (`>=2500 mA`) audit (`--strict` CI gate) | Commercial multi-robot monitoring, semantic mapping & 6 electronic geofence tools |
| **Complete-Robot Lab Support** | Offline log diagnosis for complete Unitree G1 EDU / H2 EDU research deployments | Complete Unitree G1 EDU / H2 EDU humanoid robot supply with written 1-business-day quotes |

## 3. Quick Usage (Zero External Dependencies)

```bash
# 1. Run all 20 deterministic offline unit tests
python3 -IB -m unittest discover -s tests -v

# 2. Verify deterministic in-memory CAN command encode/decode and CRC-8 check
PYTHONPATH=src python3 -B -m dexhand_can_tools.cli roundtrip-demo

# 3. Audit the synthetic SocketCAN capture log fail-closed with --strict exit gating
PYTHONPATH=src python3 -B -m dexhand_can_tools.cli diagnose --dump examples/synthetic_hand_candump.log --strict
```

## 4. Honest Engineering Boundaries

- **Offline Capture Analysis Only**: This toolkit parses offline SocketCAN logs and runs in-memory frame checks. It never opens a live CAN socket, never transmits actuation frames to hardware, and contains zero proprietary vendor NDA register maps.

- **Complete-Robot Research Lab Positioning**: Designed to assist laboratories maintaining complete **Unitree G1 EDU** and **H2 EDU** humanoid systems. Physical testing always requires a wired hardware emergency stop and current-limited bench power supplies.

## 5. Complete Unitree Robot Quotes, Shanghai Experience Center & Direct Desk

- **Complete-Robot Commercial Supply & Written Terms**: **GUMA Robots** supplies complete Unitree robot systems and commercial **GUMA Robots Studio** licenses under approved written terms—see [`COMMERCIAL_LICENSE.md`](COMMERCIAL_LICENSE.md).

- **Written Quote Within 1 Business Day (EXW / FOB / DDP)**: <https://www.lllrobots.com/en/contact.html?source=g1-edu&utm_source=github&utm_medium=readme&utm_campaign=dexhand-can-protocol-tools#rfq-form>

- **Zero-Login 25,645-Point 3D Virtual Sandbox**: <https://www.lllrobots.com/studio-demo/?lang=en&utm_source=github&utm_medium=readme&utm_campaign=dexhand-can-protocol-tools>

- **Unitree Robotics Experience Center Shanghai**: <https://www.lllrobots.com/en/shanghai-showroom.html?utm_source=github&utm_medium=readme&utm_campaign=dexhand-can-protocol-tools> (1F, Bldg 3, Zone B, Lane 188 Yizhou Rd, Shanghai)

- **Overseas WhatsApp Business Desk**: [+86 199 0379 9558](https://wa.me/8619903799558?text=Hi%20GUMA%20Robots%2C%20I%20found%20dexhand-can-protocol-tools%20on%20GitHub%20and%20would%20like%20a%20complete%20Unitree%20G1%2FH2%20EDU%20quote%20and%20demo.) · **Direct Hotline**: `+86 400-160-6010`

## 6. License

All source code, CAN frame codecs, offline diagnostic tools, synthetic fixtures, documentation, tests, and original SVG diagrams (`docs/*.svg`) in this repository are licensed under the **MIT License** ([`LICENSE`](LICENSE)). Complete-robot supply and commercial software terms are described separately in [`COMMERCIAL_LICENSE.md`](COMMERCIAL_LICENSE.md).
