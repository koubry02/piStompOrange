#!/usr/bin/env python3
"""The log report (logreport.py): every personal detail out (IPs, MACs, Wi-Fi names and passwords, paired devices,
the pedal's name, e-mails, tokens and keys, web query strings), everything else kept as it reads (times, versions,
plugin names, numbers, paths), and the whole report built from a stand-in pedal.
Run: python3 scripts/log-test/test_logs.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../userpatches/overlay/rootfs/usr/lib/pso"))
import logreport  # noqa: E402

fails = 0


def check(what, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what + (" (%s)" % detail if detail else ""))
    fails += 0 if ok else 1


conf = {"PSO_AP_SSID": "Koubry Pedal", "PSO_AP_PSK": "hunter2secret", "PSO_CLIENT_SSID": "Livebox-7F3A", "PSO_CLIENT_PSK": "MyHomePass99",
        "PSO_BUFFER": "128", "PSO_WIFI_MODE": "client"}
TOKEN = "q8Zr2kLm9Xv4Tn7Bw1Yc5Hd3Jf6Gs0Pa"
personal = [
    ("an IPv4 address", "client 192.168.1.42 connected", "192.168.1.42"),
    ("an IPv6 address", "listening on fe80::1c2b:3aff:fe4d:5e6f%wlan0", "fe80::1c2b"),
    ("a full IPv6 address", "from 2a01:cb00:1234:5600:1c2b:3aff:fe4d:5e6f", "2a01:cb00"),
    ("a MAC address", "wlan0: associated with 3c:52:82:aa:bb:cc", "3c:52:82:aa:bb:cc"),
    ("a MAC address after a colon", "kernel: sprdwl:mac_addr:3c:52:82:aa:bb:cd", "3c:52:82:aa:bb:cd"),
    ("a MAC address after a hex-looking word", "hci0 id:3c:52:82:aa:bb:ce up", "3c:52:82:aa:bb:ce"),
    ("a MAC address with dashes", "bdaddr=3C-52-82-AA-BB-CF", "3C-52-82-AA-BB-CF"),
    ("a Bluetooth address", "bluealsa: device /org/bluez/hci0/dev_F4_7B_09_11_22_33", "F4_7B_09_11_22_33"),
    ("the hotspot's name", "hostapd: ssid 'Koubry Pedal' started", "Koubry Pedal"),
    ("the home Wi-Fi's name", "joined livebox-7f3a", "livebox-7f3a"),
    ("the hotspot password", "psk=hunter2secret", "hunter2secret"),
    ("the home Wi-Fi password, alone on a line", "MyHomePass99", "MyHomePass99"),
    ("a paired phone's name", "Connected: Yassine's Galaxy S24", "Yassine's Galaxy"),
    ("the pedal's name on the network", "hostname orangepizero3-a1b2 up", "orangepizero3-a1b2"),
    ("an e-mail address", "account someone.name+x@gmail.com", "someone.name"),
    ("a TONE3000 key", "using t3k_cs_AbCdEf123456_xyz for search", "t3k_cs_AbCdEf123456"),
    ("a GitHub token", "auth ghp_abcdefghijklmnopqrstuvwxyz0123456789", "ghp_abcdef"),
    ("the API token", "token check failed for " + TOKEN, TOKEN),
    ("a password after a word", 'password: "s3cr3t pass"', "s3cr3t"),
    ("a web address's query", "GET https://www.tone3000.com/api/v1/tones?user=koubry&page=2", "user=koubry"),
    ("a bearer header", "Authorization: Bearer abc.def.ghi", "abc.def.ghi"),
]
for what, line, secret in personal:
    out = logreport.scrub(line, [conf["PSO_AP_SSID"], conf["PSO_CLIENT_SSID"], conf["PSO_AP_PSK"], conf["PSO_CLIENT_PSK"],
                                 TOKEN, "orangepizero3-a1b2", "Yassine's Galaxy S24"])
    check("takes out " + what, secret.lower() not in out.lower(), out)

kept = [
    "[  123.456789] mod-host[812]: loaded effect_3",
    "Dec 26 12:30:01 jack: xrun of 2.31 ms at 128 frames",
    "pso-agent: version 0.2.73, update pack 0.2.73-12",
    "/usr/lib/lv2/neural_amp_modeler.lv2/neural_amp_modeler.so",
    "cpu policy0: schedutil, 1512 of 1512 MHz, 48.2 C",
    "https://github.com/koubry02/piStompOrange#pickup",
    "Speaker Cabinets IRs/piStompOrange/piStompOrange 2x12.wav",
    "loaded preset Orange Crunch (22 blocks) in 1.84 s",
    "pso-jam: chords in the key of A, the key change heard at bar 9",
]
for line in kept:
    out = logreport.scrub(line, [conf["PSO_AP_SSID"], conf["PSO_CLIENT_SSID"]])
    check("keeps: " + line[:50], out == line, out)


def fake_sh(cmd, timeout=10):
    if cmd[:1] == ["journalctl"]:
        return "\n".join(l for _, l, _ in personal) + "\n[  5.000000] pso-jam: playing Rock at 112 bpm"
    if cmd[:2] == ["cat", "/proc/device-tree/model"]:
        return "OrangePi Zero3\x00"
    if cmd[:1] == ["uname"]:
        return "6.12.1-current-sunxi64"
    if cmd[:1] == ["uptime"]:
        return "up 3 hours"
    return ""


diag = {"temp_c": 51.0, "xruns": "2", "failed": [], "cpu": [{"policy": "policy0", "governor": "performance", "mhz": 1512,
        "top_mhz": 1512, "capped": False}], "cards": " 0 [USB]: Scarlett 2i2 USB"}
rep = logreport.build(fake_sh, conf, "0.2.73", diag, token=TOKEN, hostname="orangepizero3-a1b2", bt_names=["Yassine's Galaxy S24"],
                      extra={"update": '{"state": "idle", "url": "https://x.example/p.zip?sig=abc123"}'})
leaks = [s for _, _, s in personal if s.lower() in rep.lower()] + [v for v in ("hunter2secret", "MyHomePass99", "sig=abc123") if v in rep]
check("the whole report: none of it left", not leaks, ", ".join(leaks))
check("... and it still says what happened", "pso-jam: playing Rock at 112 bpm" in rep and "OrangePi Zero3" in rep and "0.2.73" in rep
      and "PSO_BUFFER=128" in rep and "Scarlett 2i2" in rep and "dropouts this boot 2" in rep)
check("... settings never list Wi-Fi names or passwords", "PSO_AP_SSID" not in rep and "PSO_CLIENT_PSK" not in rep)
print("ALL GOOD" if not fails else "%d FAILED" % fails)
sys.exit(1 if fails else 0)
