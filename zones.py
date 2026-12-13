"""Play Light Studio RGB frames on a verified, already enrolled Tuya strip.

The reference for combination mode is SmearFormater in Tuya's Strip Lights
Template. Only use a layout and transport observed in a live device response.
"""

import argparse
import base64
import binascii
import colorsys
import json
import re
import struct
import sys
import time
from pathlib import Path

from authorize import Stop, connect_session, find_strip, summary
from link import connect_lamp
from motion import MotionDriver, inspect_scene
from stick import read

ROOT = Path(__file__).resolve().parent
NAMES = ("double-orbit", "boiler-gold")
PAINT = "paint_colour_data"


def load_frames(name):
    data = json.loads((ROOT / "designs" / f"{name}-rgb.json").read_text(encoding="utf-8"))
    if (
        data["format"] != "rgb8-hex"
        or data["pixels"] != 60
        or data["fps"] != 20
        or len(data["frames"]) != 240
    ):
        raise Stop("Unexpected RGB export. Expected a 12-second strip animation.")
    frames = [bytes.fromhex(f) for f in data["frames"]]
    if any(len(row) != 180 or max(row) > 51 for row in frames):
        raise Stop("A frame has the wrong size or exceeds the 20% brightness limit.")
    return frames


def reported_layout(value):
    if not isinstance(value, str) or len(value) > 1024:
        raise Stop("No readable paint control.")
    as_hex = bool(re.fullmatch(r"(?:[0-9a-fA-F]{2})+", value))
    try:
        raw = bytes.fromhex(value) if as_hex else base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise Stop("Unrecognized zone encoding.") from exc
    if len(raw) < 5 or raw[:2] != bytes([0, 3]) or raw[2] not in (0, 1):
        raise Stop("Need an active multicolor combination from the device to confirm its format.")
    zones = raw[3]
    if not 2 <= zones <= 40 or len(raw) != 5 + 6 * zones:
        raise Stop("The reported colors do not identify one color per zone.")
    for hue, sat, level in struct.iter_unpack(">HHH", raw[5:]):
        if hue > 360 or sat > 1000 or level > 1000:
            raise Stop("Unexpected color range on this strip.")
    return raw[:5], as_hex


def convert(frame, layout):
    header, as_hex = layout
    zones = header[3]
    packet = bytearray(header)
    for i in range(zones):
        left, right = round(i * 60 / zones), round((i + 1) * 60 / zones)
        rgb = [sum(frame[left * 3 + c : right * 3 : 3]) / (255 * (right - left)) for c in range(3)]
        h, s, v = colorsys.rgb_to_hsv(*rgb)
        packet.extend(struct.pack(">HHH", round(360 * h) % 360, round(1000 * s), round(1000 * v)))
    return packet.hex() if as_hex else base64.b64encode(packet).decode("ascii")


def read_state(lamp):
    answer = lamp.status()
    if not isinstance(answer, dict) or not isinstance(answer.get("dps"), dict):
        raise Stop("No authenticated LAN response. Check whether both devices can communicate over Wi-Fi.")
    return answer["dps"]


def layout_for(strip, state):
    names = {str(k): v.get("status_code") for k, v in strip.local_strategy.items()}
    if PAINT not in strip.function or names.get("61") != PAINT:
        raise Stop("The paired strip did not confirm local zone control on channel 61.")
    if names.get("20") != "switch_led" or names.get("21") != "work_mode":
        raise Stop("Missing the local power and mode mapping.")
    if state.get("20") is not True or state.get("21") != "colour":
        raise Stop("Turn on the strip and select a multicolor combination first.")
    return reported_layout(state.get("61"))


def send(lamp, value):
    result = lamp.set_multiple_values({"61": value})
    if isinstance(result, dict) and ("Error" in result or "Err" in result):
        raise Stop("The strip rejected a paint command.")


def play(lamp, strip, shows):
    start_state = read_state(lamp)
    layout = layout_for(strip, start_state)
    print("Confirmed zone count", layout[0][3], flush=True)
    # Limit updates to four per second. Drop stale frames on a slow connection.
    encoded = [[convert(frame, layout) for frame in frames[::5]] for frames in shows]
    original = start_state["61"]
    try:
        for sequence in encoded:
            send(lamp, sequence[0])
            time.sleep(0.5)
            if read_state(lamp).get("61") != sequence[0]:
                raise Stop("The strip did not echo the first frame. No streaming attempted.")
            print("First frame confirmed by the strip.", flush=True)
            start = time.monotonic()
            index = 1
            while index < len(sequence) - 1:
                time.sleep(max(0, start + index * 0.25 - time.monotonic()))
                index = max(index, int((time.monotonic() - start) * 4))
                if index >= len(sequence) - 1:
                    break
                send(lamp, sequence[index])
                index += 1
            time.sleep(max(0, start + (len(sequence) - 1) * 0.25 - time.monotonic()))
            send(lamp, sequence[-1])
            time.sleep(0.4)
            if read_state(lamp).get("61") != sequence[-1]:
                raise Stop("Last frame not confirmed.")
            print("End frame confirmed.", flush=True)
    finally:
        send(lamp, original)
        time.sleep(0.5)
        if read_state(lamp).get("61") != original:
            raise Stop("Could not verify restoration of the previous pattern.")
        print("Original pattern confirmed.")


def play_feit(lamp, shows):
    """Use the eight-color combination accepted by the paired Feit strip."""
    initial = read(lamp)
    _, saved = inspect_scene(lamp)
    driver = MotionDriver(lamp, initial, saved)
    try:
        driver.start()
        for frames in shows:
            start = time.monotonic()
            for idx in range(48):
                time.sleep(max(0, start + idx / 4 - time.monotonic()))
                row = frames[5 * idx]
                rgb = []
                for i in range(8):
                    left = round(i * 60 / 8)
                    right = round((i + 1) * 60 / 8)
                    rgb.append(
                        tuple(
                            round(sum(row[3 * left + c : 3 * right : 3]) / (right - left)) for c in range(3)
                        )
                    )
                driver.confirmed(rgb)
            print("Completed a 48-frame pass.")
    finally:
        print(driver.restore() or "No paint change to restore.")


def main():
    parser = argparse.ArgumentParser(description="Play zone animations with Tuya device sharing.")
    parser.add_argument("design", choices=(*NAMES, "both"))
    parser.add_argument("--name", default="Smart Color Strip Light")
    args = parser.parse_args()
    shows = [load_frames(name) for name in (NAMES if args.design == "both" else [args.design])]
    manager = connect_session()
    try:
        strip = find_strip(manager, args.name)
        summary(strip)
        lamp = connect_lamp(strip)
        try:
            if getattr(strip, "category", None) == "hcdd":
                play_feit(lamp, shows)
            else:
                play(lamp, strip, shows)
        finally:
            lamp.close()
    finally:
        try:
            manager.unload()
        except Exception:
            print("Tuya sign-out unconfirmed. This process did not save a session.")


if __name__ == "__main__":
    try:
        main()
    except Stop as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        sys.exit(f"Strip control interrupted ({type(exc).__name__}). Check the strip before continuing.")
