"""Match an authorized lamp to a local Tuya announcement without sending controls."""

import ipaddress
import re
import subprocess

import tinytuya
from authorize import Stop

_PRIVATE = tuple(ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
_CONTROLS = {"20": ("switch_led",), "21": ("work_mode",), "24": ("colour_data", "colour_data_v2")}


def _command(*args):
    return subprocess.check_output(args, text=True, timeout=3, stderr=subprocess.DEVNULL).strip()


def _default_interface():
    """Read the default interface and its DHCP subnet on macOS, if available."""
    try:
        route = _command("/sbin/route", "-n", "get", "default")
        match = re.search(r"^\s*interface:\s*([a-zA-Z0-9_.-]+)\s*$", route, re.MULTILINE)
        if not match:
            return None
        name = match[1]
        addr = _command("/usr/sbin/ipconfig", "getifaddr", name)
        mask = _command("/usr/sbin/ipconfig", "getoption", name, "subnet_mask")
        interface = ipaddress.IPv4Interface(f"{addr}/{mask}")
        if mask != str(interface.netmask) or not interface.network.prefixlen:
            return None
        return interface
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _valid_address(value):
    if not isinstance(value, str):
        raise Stop("No local IPv4 address was announced.")
    try:
        addr = ipaddress.IPv4Address(value)
    except ValueError:
        raise Stop("The announced address is not IPv4.") from None
    if addr.is_loopback or addr.is_multicast or addr.is_reserved or addr.is_link_local or int(addr) < 2**24:
        raise Stop("The announced address is not a usable LAN destination.")
    return addr


def _lan_address(value):
    addr = _valid_address(value)
    interface = _default_interface()
    if interface and addr in interface.network:
        if addr in (interface.ip, interface.network.network_address, interface.network.broadcast_address):
            raise Stop("The announced address is not a separate LAN host.")
    elif not any(addr in network for network in _PRIVATE) or addr.packed[-1] in (0, 255):
        raise Stop("The announced address is outside the local subnet and private LAN ranges.")
    return str(addr)


def _check_controls(strip):
    strategy = getattr(strip, "local_strategy", None)
    if not isinstance(strategy, dict):
        raise Stop("Missing the LAN control mapping.")
    for number, allowed in _CONTROLS.items():
        fields = [strategy[i] for i in (number, int(number)) if i in strategy]
        if len(fields) != 1 or not isinstance(fields[0], dict) or fields[0].get("status_code") not in allowed:
            raise Stop(f"The strip did not confirm the expected control on channel {number}.")


def connect_lamp(strip):
    """Return a client for the selected device, using only its local announcement."""
    key = getattr(strip, "local_key", None)
    device_id = getattr(strip, "id", None)
    if not (
        getattr(strip, "online", False)
        and getattr(strip, "support_local", False)
        and isinstance(key, str)
        and len(key) == 16
        and key.isascii()
        and key.strip()
        and isinstance(device_id, str)
        and device_id.strip()
    ):
        raise Stop("The selected strip is not online with a usable local key and LAN control.")
    _check_controls(strip)
    match = tinytuya.find_device(dev_id=device_id)
    if not isinstance(match, dict) or match.get("id") != device_id:
        raise Stop("No local announcement matched this strip.")
    addr = _lan_address(match.get("ip"))
    # Tuya's account IP may be the gateway's public IP. Trust only the
    # matching LAN announcement and reject conflicting packet metadata.
    packet = match.get("data", {})
    if (
        not isinstance(packet, dict)
        or packet.get("gwId", device_id) != device_id
        or packet.get("ip", addr) != addr
    ):
        raise Stop("The announcement contains conflicting strip information.")
    version = str(match.get("version"))
    if version not in ("3.3", "3.4", "3.5"):
        raise Stop("Unexpected LAN protocol.")
    return tinytuya.Device(
        device_id,
        addr,
        key,
        version=float(version),
        persist=True,
        connection_timeout=3,
        connection_retry_limit=1,
        send_retry_limit=0,
    )
