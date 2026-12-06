#!/usr/bin/env python3
"""Render a local build from the checked-in templates; never commit the output."""
import argparse
import base64
import ipaddress
import math
import os
import re
import struct
import wave
from pathlib import Path

root = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--pi-ip", required=True, type=ipaddress.IPv4Address)
p.add_argument("--tv-ip", required=True, type=ipaddress.IPv4Address)
p.add_argument("--lan", required=True, type=ipaddress.IPv4Network)
p.add_argument("--tls-host", default="jarvis.example.test")
p.add_argument("--gmail-account", default="owner@example.test")
p.add_argument("--mail-pair-file", type=Path)
p.add_argument("--out", type=Path, default=root / "build")
a = p.parse_args()
if a.pi_ip not in a.lan or a.tv_ip not in a.lan or a.pi_ip == a.tv_ip:
    p.error("Pi and TV must have distinct addresses in the LAN subnet")
if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*\.[a-zA-Z]{2,63}", a.tls_host):
    p.error("Enter a hostname (no scheme or port)")
if not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}", a.gmail_account):
    p.error("Enter the Gmail account authorized for OAuth")
pair = "GMAIL_DISABLED"
if a.mail_pair_file:
    if a.mail_pair_file.stat().st_mode & 0o077:
        p.error("The pairing file must be mode 0600")
    pair = a.mail_pair_file.read_text().strip()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{20,128}", pair):
        p.error("Invalid pairing secret")
replacements = {
    "__PI_IP__": str(a.pi_ip), "__PI_IP_REGEX__": str(a.pi_ip).replace(".", r"\."),
    "__TV_IP__": str(a.tv_ip), "__LAN_CIDR__": str(a.lan),
    "__TLS_HOST__": a.tls_host, "__GMAIL_ACCOUNT__": a.gmail_account,
    "__MAIL_PAIR__": pair,
}
out = a.out.resolve()
if out.exists():
    p.error("Output already exists; choose a fresh directory")
os.umask(0o077)
out.mkdir(parents=True)
for component in ("tv", "pi", "experiments"):
    for path in sorted((root / component).rglob("*")):
        if path.suffix not in {".xml", ".html", ".js", ".css", ".py", ".b64"}:
            continue
        target = out / path.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".b64":
            target.with_suffix("").write_bytes(base64.b64decode(path.read_bytes()))
            continue
        source = path.read_text(encoding="utf-8")
        for marker, value in replacements.items():
            source = source.replace(marker, value)
        if re.search(r"__(?:PI_IP(?:_REGEX)?|TV_IP|LAN_CIDR|TLS_HOST|GMAIL_ACCOUNT|MAIL_PAIR)__", source):
            raise RuntimeError(f"Unresolved placeholder in {path.name}")
        target.write_text(source, encoding="utf-8")
# A short synthetic tone for exercising audio and mouth movement with no API calls.
with wave.open(str(out / "pi/expressions/demo.wav"), "wb") as w:
    rate = 16000
    w.setparams((1, 2, rate, 0, "NONE", "not compressed"))
    data = bytearray()
    for i in range(3 * rate):
        t = i / rate
        amp = max(0, math.sin(2 * math.pi * 2 * t)) ** 2
        data.extend(struct.pack("<h", int(6500 * amp * math.sin(2 * math.pi * 280 * t))))
    w.writeframes(data)
print(f"Local build written to {out}")
