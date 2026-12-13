"""Offline connection tests. Discovery, client, and macOS network calls are mocked."""

import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import call, patch

from authorize import Stop
from link import connect_lamp


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.strip = SimpleNamespace(
            id="lab-strip",
            local_key="0123456789abcdef",
            online=True,
            support_local=True,
            ip="203.0.113.50",
            function={},
            local_strategy={
                20: {"status_code": "switch_led"},
                21: {"status_code": "work_mode"},
                24: {"status_code": "colour_data_v2"},
            },
        )
        self.announce = self.enterContext(patch("link.tinytuya.find_device"))
        self.client = self.enterContext(patch("link.tinytuya.Device"))
        self.mac = self.enterContext(patch("link._command"))
        self.mac.side_effect = self.route
        self.record = {"id": "lab-strip", "ip": "198.51.100.98", "version": "3.5"}
        self.announce.return_value = self.record

    @staticmethod
    def route(*args):
        return {
            ("/sbin/route", "-n", "get", "default"): "gateway: 198.51.100.65\n  interface: en0\n flags: <UP>",
            ("/usr/sbin/ipconfig", "getifaddr", "en0"): "198.51.100.74",
            ("/usr/sbin/ipconfig", "getoption", "en0", "subnet_mask"): "255.255.255.192",
        }[args]

    def test_public_subnet_and_different_cloud_ip(self):
        self.record["data"] = {"gwId": self.strip.id, "ip": self.record["ip"]}
        self.assertIs(connect_lamp(self.strip), self.client.return_value)
        self.announce.assert_called_once_with(dev_id="lab-strip")
        self.client.assert_called_once_with(
            "lab-strip",
            "198.51.100.98",
            self.strip.local_key,
            version=3.5,
            persist=True,
            connection_timeout=3,
            connection_retry_limit=1,
            send_retry_limit=0,
        )
        self.assertIn(call("/usr/sbin/ipconfig", "getoption", "en0", "subnet_mask"), self.mac.call_args_list)

    def test_private_with_unavailable_interface_and_string_keys(self):
        self.mac.side_effect = subprocess.TimeoutExpired("route", 3)
        self.strip.local_strategy = {str(k): v for k, v in self.strip.local_strategy.items()}
        self.strip.local_strategy["24"]["status_code"] = "colour_data"
        for ip, ver in [("10.0.0.1", "3.3"), ("172.16.4.50", 3.4), ("192.168.0.125", "3.5")]:
            self.record.update(ip=ip, version=ver)
            self.assertIs(connect_lamp(self.strip), self.client.return_value)

    def test_reject_invalid_address(self):
        for ip in [
            "",
            None,
            123,
            "198.51.100.63",
            "198.51.100.64",
            "198.51.100.127",
            "198.51.100.74",
            "198.51.100.128",
            "224.0.0.1",
            "255.255.255.255",
            "0.0.0.0",
            "0.1.2.3",
            "127.0.0.1",
            "169.254.0.10",
            "::1",
            "host.example.com",
            "172.32.3.4",
            "10.4.3.255",
        ]:
            with self.subTest(ip=ip), self.assertRaises(Stop):
                self.record["ip"] = ip
                connect_lamp(self.strip)
        self.client.assert_not_called()

    def test_fail_closed_without_reliable_netmask(self):
        for mask in ["", "0.0.0.0", "255.0.255.0", "0.0.0.255"]:
            self.mac.side_effect = ["interface: en0", "198.51.100.74", mask]
            with self.subTest(mask=mask), self.assertRaises(Stop):
                connect_lamp(self.strip)
        self.client.assert_not_called()

    def test_no_matching_announcement(self):
        for change in [
            {"id": "other"},
            {"version": 3.1},
            {"version": None},
            {"data": {"gwId": "other"}},
            {"data": {"ip": "198.51.100.95"}},
        ]:
            self.announce.return_value = {**self.record, **change}
            with self.subTest(change=change), self.assertRaises(Stop):
                connect_lamp(self.strip)
        self.client.assert_not_called()

    def test_discovery_requires_authorized_strip(self):
        for field, bad in [
            ("online", False),
            ("support_local", False),
            ("local_key", ""),
            ("local_key", None),
            ("id", ""),
            ("local_strategy", {}),
            ("local_strategy", None),
        ]:
            with self.subTest(field=field), patch.object(self.strip, field, bad), self.assertRaises(Stop):
                connect_lamp(self.strip)
        for number in [20, 21, 24]:
            for key in (number, str(number)):
                with (
                    patch.dict(self.strip.local_strategy, {key: {"status_code": "other"}}),
                    self.assertRaises(Stop),
                ):
                    connect_lamp(self.strip)
        self.announce.assert_not_called()
        self.client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
