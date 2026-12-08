> **⭐ Part of the All-in-One [GUMA Unitree Toolkit (`guma-unitree-devkit`)](https://github.com/guma-robots/guma-unitree-devkit)** — install the complete Unitree engineering stack with one command, or try the **[Zero-Login 3D Sandbox](https://www.lllrobots.com/studio-demo/?lang=en&utm_source=github&utm_medium=module_banner)**.

<div align="center">
  <h1>CAN 2.0 Robotic Actuator Protocol Tools</h1>
  <p><strong>Lightweight Python CAN 2.0A/2.0B frame encoder, CRC-8 checker, and SocketCAN <code>candump</code> log analyzer for robotic actuator labs.</strong></p>
  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-2563EB?style=flat-square" alt="License MIT"></a>
    <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+">
    <img src="https://img.shields.io/badge/Protocol-CAN_2.0A%2F2.0B_%7C_SocketCAN-0F172A?style=flat-square" alt="CAN 2.0 and SocketCAN">
    <a href="https://github.com/guma-robots/guma-unitree-devkit"><img src="https://img.shields.io/badge/Toolkit-guma--unitree--devkit-16A34A?style=flat-square" alt="GUMA Unitree Toolkit"></a>
  </p>
  <p>
    <img src="https://www.lllrobots.com/assets/github-media/quickstart_terminal_preview.png" width="88%" alt="CLI Terminal Preview">
  </p>
</div>

## What It Does

- **CAN 2.0A / 2.0B Frame Codec**: Encode and decode standard 11-bit and extended 29-bit frames with built-in CRC-8 (`0x07`) verification.
- **SocketCAN Log Diagnostics**: Replay `candump` captures to detect missing heartbeats, temperature spikes, and over-current faults before hardware tests.
- **Zero External Dependencies**: Pure Python 3.10+ standard library utility for Unitree G1 EDU &amp; H2 EDU robotics labs.

## ⚡ Quickstart

```bash
pip install --no-deps git+https://github.com/guma-robots/dexhand-can-protocol-tools.git
dexhand-can-cli roundtrip-demo
dexhand-can-cli diagnose --dump examples/synthetic_hand_candump.log --strict
```

This utility powers `guma can` inside **[GUMA Unitree Toolkit](https://github.com/guma-robots/guma-unitree-devkit)**.

<details>
<summary><strong>Development &amp; Local Tests</strong></summary>

```bash
python3 -IB -m unittest discover -s tests -v
```

- Parses saved `candump` captures only and never opens live CAN interfaces.

</details>

## License

Code and documentation are released under [MIT](LICENSE). Optional commercial integration terms are in [`COMMERCIAL_LICENSE.md`](COMMERCIAL_LICENSE.md).
