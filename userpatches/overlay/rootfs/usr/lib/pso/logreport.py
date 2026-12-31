"""The pedal's log report: one plain-text file the app saves and shares (Settings, Help, Send logs) when something
goes wrong, so a problem can be read without access to the pedal. Nothing is sent by the pedal itself.

What it holds: versions, the board and its audio interface, the CPU and temperature, dropouts, failed services, what
the agent and the audio services wrote this boot and the end of the boot before, and the kernel's warnings.

What it never holds (scrub()): IP addresses (v4 and v6), MAC and Bluetooth addresses, Wi-Fi names and passwords, the
names of paired phones and Bluetooth devices, the pedal's name on the network, e-mail addresses, the API token, TONE3000
and other keys, anything after "password", "psk", "token", "key" or "secret", and the query part of web addresses.
Each is replaced by a fixed word in brackets, so the report still reads ("connected to [wifi] from [ip]").
"""
import re
import time

MAX_BYTES = 1500000

IPV4 = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
# IPv6: all eight groups (so times like 12:30:01 never match), or the short form with "::"
IPV6 = re.compile(r"(?<![\w:])(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}(?:%\w+)?(?![\w:])|"
                  r"(?<![\w:])(?:[0-9a-fA-F]{1,4}:){0,6}:(?::?[0-9a-fA-F]{1,4}){1,7}(?:%\w+)?(?![\w:])")
# MAC and Bluetooth addresses, also right after a colon ("mac_addr:..."), and longer runs of them
MAC = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:_-]){5,}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
KEYS = re.compile(r"\b(?:t3k_[A-Za-z0-9_]+|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,})")
SECRET_AFTER = re.compile(r"(?i)\b(pass(?:word|phrase)?|psk|token|(?:api|secret|private|access)[_-]?key|secret|authorization|bearer)"
                          r"(\s*[:=]\s*|\s+)((?:Bearer|Basic|Token)\s+)?(\"[^\"]*\"|'[^']*'|\S+)")
QUERY = re.compile(r"(https?://[^\s?#\"']+)\?[^\s\"']*")
LONG_TOKEN = re.compile(r"(?<![\w/.-])[A-Za-z0-9_-]{32,}(?![\w/.-])")   # long random strings: tokens, session ids


def scrub(text, names=()):
    """text with every personal detail replaced; names: words known to be personal here (Wi-Fi names, the pedal's
    name, paired devices, the token), longest first so one inside another goes whole."""
    for n in sorted({n for n in names if n and len(n) >= 3}, key=len, reverse=True):
        text = re.sub(re.escape(n), "[name]", text, flags=re.I)
    text = EMAIL.sub("[email]", text)
    text = KEYS.sub("[key]", text)
    text = SECRET_AFTER.sub(lambda m: m.group(1) + m.group(2) + (m.group(3) or "") + "[hidden]", text)
    text = QUERY.sub(lambda m: m.group(1) + "?[hidden]", text)
    text = MAC.sub("[mac]", text)
    text = IPV6.sub("[ip]", text)
    text = IPV4.sub("[ip]", text)
    text = LONG_TOKEN.sub("[id]", text)
    return text


def build(sh, conf, version, diag, token="", hostname="", bt_names=(), extra=None):
    """The whole report as text. sh(cmd, timeout) runs a command and returns its output ("" on failure)."""
    names = [conf.get(k, "") for k in conf if re.match(r"PSO_(AP|CLIENT)_(SSID|PSK)", k)]
    names += [token, hostname] + list(bt_names)
    out = []

    def part(title, body):
        out.append("\n==== %s\n%s\n" % (title, (body or "").rstrip() or "(nothing)"))

    out.append("piStompOrange log report\nmade %s (pedal clock, UTC)\nversion %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), version))
    part("board", "\n".join(x for x in (sh(["cat", "/proc/device-tree/model"]).replace("\x00", ""), sh(["uname", "-r"]),
                                        "uptime " + sh(["uptime", "-p"])) if x))
    part("settings", "\n".join("%s=%s" % (k, v) for k, v in sorted(conf.items())
                               if k in ("PSO_WIFI_MODE", "PSO_AP_BAND", "PSO_AP_CHANNEL", "PSO_BUFFER", "PSO_AUDIO_DEVICE",
                                        "PSO_LEDS", "PSO_COUNTRY", "PSO_MASTER_IN", "PSO_MASTER_OUT")))
    d = diag or {}
    part("health", "\n".join([
        "temperature %s C" % d.get("temp_c"),
        "dropouts this boot %s" % d.get("xruns"),
        "failed services: %s" % (", ".join(d.get("failed") or []) or "none"),
    ] + ["cpu %s: %s, %s of %s MHz%s" % (c.get("policy"), c.get("governor"), c.get("mhz"), c.get("top_mhz"),
                                        " (capped)" if c.get("capped") else "") for c in d.get("cpu") or []]))
    part("audio interfaces", d.get("cards", ""))
    for title, body in (extra or {}).items():
        part(title, body)
    units = ["-u", "pso-*", "-u", "jack", "-u", "mod-host", "-u", "mod-ui", "-u", "bluealsa*"]
    part("this boot: the pedal's services (last 3000 lines)",
         sh(["journalctl", "-b", "--no-pager", "-o", "short-monotonic", "-n", "3000"] + units, timeout=20))
    part("this boot: warnings and errors from everything (last 300)",
         sh(["journalctl", "-b", "-p", "warning", "--no-pager", "-o", "short-monotonic", "-n", "300"], timeout=20))
    part("the boot before: the pedal's services (last 800 lines)",
         sh(["journalctl", "-b", "-1", "--no-pager", "-o", "short-monotonic", "-n", "800"] + units, timeout=20))
    part("kernel warnings this boot (last 200)",
         sh(["journalctl", "-k", "-b", "-p", "warning", "--no-pager", "-o", "short-monotonic", "-n", "200"], timeout=20))
    text = scrub("".join(out), names)
    if len(text.encode()) > MAX_BYTES:           # never reached with these line counts (about 0.6 MB at most)
        text = text.encode()[:MAX_BYTES].decode("utf-8", "ignore") + "\n(cut: the report was over 1.5 MB)\n"
    return text
