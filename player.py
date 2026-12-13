"""Play exported color palettes on a paired Tuya RGB light, locally."""

import argparse
import colorsys
import getpass
import ipaddress
import json
import os
import re
import sys
import time
from pathlib import Path

DEFAULT = {
    "colors": ["#250869", "#00eac4", "#47ffe8", "#3e56fb", "#ca39f4", "#400894"],
    "brightness": 20,
    "seconds": 2,
    "effect": "wash",
}


def read_design(path):
    if path and path.stat().st_size > 65536:
        raise ValueError("Choose a palette JSON file under 64 KB.")
    design = json.loads(path.read_text(encoding="utf-8")) if path else DEFAULT
    if not isinstance(design, dict):
        raise ValueError("Expected a palette object.")
    colors = design.get("colors")
    if (
        not isinstance(colors, list)
        or not 1 <= len(colors) <= 32
        or not all(isinstance(c, str) and re.fullmatch("#[0-9a-fA-F]{6}", c) for c in colors)
    ):
        raise ValueError("Choose 1–32 hex colors, each like #c6a35b.")
    for field, low, high in [("brightness", 5, 35), ("seconds", 1, 8)]:
        v = design.get(field)
        if type(v) is not int or not low <= v <= high:
            raise ValueError(f"Set {field} between {low} and {high}.")
    if design.get("effect", "wash") not in ("wash", "chase", "aurora", "comet", "mirror", "orbit", "sparks"):
        raise ValueError("Unknown animation.")
    return design


def hsv(color, brightness):
    rgb = [channel / 255 for channel in bytes.fromhex(color[1:])]
    h, s, v = colorsys.rgb_to_hsv(*rgb)
    return f"{round(h * 360) % 360:04x}{round(s * 1000):04x}{round(v * brightness * 10):04x}"


def verified_status(device):
    response = device.status()
    data = response.get("dps") if isinstance(response, dict) else None
    if not isinstance(data, dict):
        raise RuntimeError("No authenticated status. Check pairing, IP, key and LAN protocol version.")
    value = data.get("24")
    if (
        type(data.get("20")) is not bool
        or data.get("21") not in ("white", "colour", "scene", "music")
        or not isinstance(value, str)
        or not re.fullmatch("[0-9a-fA-F]{12}", value)
        or any(int(value[i : i + 4], 16) > limit for i, limit in [(0, 360), (4, 1000), (8, 1000)])
    ):
        raise RuntimeError("This light did not report the expected RGB controls. Stopped before writing.")
    return {k: data[k] for k in ("20", "21", "24")}


def send(device, changes):
    ack = device.set_multiple_values(changes)
    if isinstance(ack, dict) and ("Error" in ack or "Err" in ack):
        raise RuntimeError("The light did not acknowledge the change.")


def play(device, design, loops=1, pause=time.sleep):
    original = verified_status(device)
    sent = False
    try:
        for color in design["colors"] * loops:
            started = time.monotonic()
            value = hsv(color, design["brightness"])
            sent = True
            send(device, {"20": True, "21": "colour", "24": value})
            pause(0.30)
            state = verified_status(device)
            if not state["20"] or state["21"] != "colour" or state["24"].lower() != value:
                raise RuntimeError("Readback did not confirm the requested color. Stopping playback.")
            print("Confirmed", color, flush=True)
            pause(max(0, design["seconds"] - (time.monotonic() - started)))
    finally:
        if sent:
            try:
                send(device, original)
                pause(0.25)
                if verified_status(device) != original:
                    raise RuntimeError("Readback mismatch")
                print("Original light mode, color and power restored.")
            except Exception as exc:
                raise RuntimeError("Could not confirm restoration. Check the light.") from exc


def connect():
    import tinytuya

    address = os.environ.get("FEIT_IP")
    identifier = os.environ.get("FEIT_ID")
    version = os.environ.get("FEIT_LAN_VERSION")
    if not (address and identifier and version):
        raise ValueError(
            "No paired LAN target. Set FEIT_IP, FEIT_ID and FEIT_LAN_VERSION for your enrolled strip."
        )
    ip = ipaddress.IPv4Address(address)
    if not any(ip in ipaddress.IPv4Network(net) for net in ["192.168.0.0/16", "172.16.0.0/12", "10.0.0.0/8"]):
        raise ValueError("Use a private LAN address.")
    if version not in ("3.3", "3.4", "3.5") or not re.fullmatch(r"[A-Za-z0-9]{8,40}", identifier):
        raise ValueError("Check the LAN version and device ID.")
    if not sys.stdin.isatty():
        raise ValueError("Run in Terminal to enter the device's local key privately.")
    key = getpass.getpass("Local device key (hidden, never saved) > ")
    if not key.isascii() or len(key) != 16:
        raise ValueError("Expected a 16-byte local key.")
    return tinytuya.Device(
        identifier,
        address,
        key,
        version=float(version),
        persist=True,
        connection_retry_limit=1,
        connection_timeout=4,
        send_retry_limit=0,
    )


def main():
    parser = argparse.ArgumentParser(description="Feit Light Studio • edit / identify / preview / run")
    parser.add_argument("mode", choices=["preview", "run"], nargs="?", default="preview")
    parser.add_argument("palette", type=Path, nargs="?")
    parser.add_argument("--loops", type=int, choices=range(1, 11), default=1)
    args = parser.parse_args()
    design = read_design(args.palette)
    if design.get("effect", "wash") != "wash":
        print("Spatial effect in the editor only. This player sends the palette to the whole strip.")
    if args.mode == "preview":
        print("Offline preview • no Bluetooth or Wi-Fi access")
        for i, color in enumerate(design["colors"]):
            print(f"{i * design['seconds']:5.1f}s    {color}    {hsv(color, design['brightness'])}")
        return
    device = connect()
    try:
        play(device, design, args.loops)
    finally:
        device.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (RuntimeError, ValueError, OSError) as e:
        sys.exit(str(e))
    except Exception as e:
        sys.exit(f"Playback stopped ({type(e).__name__}). Check connectivity and power.")
