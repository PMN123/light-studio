"""One-session authorization using Tuya Device Sharing. Never persist account data."""

import logging
import os
import re
from urllib.parse import urlsplit

import qrcode
from tuya_sharing import LoginControl, Manager

class Stop(Exception):
    pass


def connect_session():
    client = os.environ.get("TUYA_CLIENT_ID", "").strip()
    schema = os.environ.get("TUYA_SCHEMA", "").strip()
    if not (client and schema):
        raise Stop("Live mode needs TUYA_CLIENT_ID and TUYA_SCHEMA for your device sharing integration.")
    import tkinter as tk
    from tkinter import simpledialog
    from PIL import ImageTk

    logging.disable(logging.CRITICAL)
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        user = simpledialog.askstring(
            "Light Studio • Tuya device sharing",
            "Temporary device sharing authorization for this Mac.\n"
            "Tuya may grant access to all devices in your account.\n"
            "Only the selected strip receives lighting commands.\n\n"
            "From Tuya Smart, go to Me → Settings → Account and Security.\n"
            "Enter the User Code below. Do not enter your password.\n"
            "OK sends the code to Tuya to request an approval QR code.",
            parent=root,
            show="•",
        )
        if not user:
            raise Stop("Authorization canceled.")
        user = user.strip()
        if not re.fullmatch("[a-zA-Z0-9_-]{5,64}", user):
            raise Stop("Check the User Code in the app.")
        login = LoginControl()
        qr = login.qr_code(client, schema, user)
        if not qr.get("success"):
            raise Stop("Tuya did not issue a QR code. Check the User Code.")
        token = qr["result"]["qrcode"]
        image = qrcode.make(f"tuyaSmart--qrLogin?token={token}", box_size=7, border=4)
        picture = ImageTk.PhotoImage(image.get_image().convert("RGB"))
        root.title("Light Studio • Tuya device sharing")
        root.configure(padx=22, pady=20)
        tk.Label(root, text="Approve access from Tuya Smart", font=("Helvetica", 18, "bold")).pack()
        tk.Label(
            root,
            text="Tap + → Scan and review the device sharing authorization.\n"
            "This local client uses Tuya’s sharing SDK. Tokens stay in memory.",
        ).pack(pady=10)
        tk.Label(root, image=picture).pack()
        approved = tk.BooleanVar(value=False)

        def finish():
            approved.set(True)
            root.withdraw()
            root.quit()

        tk.Button(root, text="I approved on my phone", command=finish).pack(pady=9)
        tk.Button(root, text="Cancel", command=root.quit).pack()
        root.protocol("WM_DELETE_WINDOW", root.quit)
        root.after(180000, root.quit)
        root.deiconify()
        root.lift()
        root.mainloop()
        if not approved.get():
            raise Stop("Approval canceled or timed out.")
        ok, info = login.login_result(token, client, user)
        if not ok:
            raise Stop("Tuya did not confirm account approval.")
        dest = urlsplit(info["endpoint"])
        if (
            dest.scheme != "https"
            or not dest.hostname
            or not dest.hostname.endswith(
                (".tuyaus.com", ".tuyaeu.com", ".tuyacn.com", ".tuyain.com", ".tuya.com", ".iotbing.com")
            )
        ):
            raise Stop("The SDK returned an unrecognized service address. No further requests sent.")
        return Manager(client, user, info["terminal_id"], info["endpoint"], info)
    finally:
        # Aqua needs to process the unmap before entering the LAN playback loop.
        root.withdraw()
        root.update_idletasks()
        root.update()
        root.destroy()


def find_strip(manager, name):
    """Read account inventory only to locate the selected strip, no logs or caches."""
    if not name.strip():
        raise Stop("A strip name is required.")
    matches = set()
    for home in manager.home_repository.query_homes():
        result = manager.customer_api.get("/v1.0/m/life/ha/home/devices", {"homeId": home.id})
        if not result.get("success"):
            raise Stop("Tuya did not provide this home's inventory.")
        for entry in result["result"]:
            if entry["name"].strip().casefold() == name.strip().casefold():
                matches.add(entry["id"])
    if len(matches) != 1:
        raise Stop(f"Expected one strip with that name, found {len(matches)}. No changes made.")
    target = manager.device_repository.query_devices_by_ids(list(matches))
    if len(target) != 1 or target[0].id not in matches:
        raise Stop("Could not verify the strip.")
    return target[0]


def summary(strip):
    print("Target online:", bool(strip.online))
    allowed = {
        "paint_colour_data",
        "dreamlight_scene_mode",
        "switch_led",
        "colour_data_v2",
        "work_mode",
        "colour_data",
        "scene_data_v2",
        "scene_data",
        "led_number",
        "light_pixel",
        "light_length",
        "segment_num",
        "light_bead",
        "segment_count",
    }
    for code, control in strip.function.items():
        if code in allowed:
            print("Tuya function", code, control.type, str(control.values)[:130])
    print("Listed status fields:", ", ".join(sorted(allowed.intersection(strip.status))) or "none")
    print("LAN advertised:", bool(strip.support_local))
    print(
        "Zone command mapping:",
        [
            (number, info.get("status_code"))
            for number, info in strip.local_strategy.items()
            if info.get("status_code") in allowed
        ],
    )


if __name__ == "__main__":
    import sys

    manager = None
    try:
        manager = connect_session()
        summary(find_strip(manager, sys.argv[1] if len(sys.argv) > 1 else "Smart Color Strip Light"))
    except Stop as error:
        sys.exit(str(error))
    except Exception as error:
        sys.exit(f"Unable to read strip information ({type(error).__name__}). No lighting commands sent.")
    finally:
        if manager:
            try:
                manager.unload()
            except Exception:
                print("The remote sign-out was not confirmed. This process did not save a session.")
