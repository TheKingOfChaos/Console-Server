"""99-console-server.rules, run by a small evaluator with udev's rule that all parent matches of one line
(KERNELS, SUBSYSTEMS, ATTRS) must hit the same device."""
import re
from fnmatch import fnmatchcase
from pathlib import Path

import pytest

RULES = Path(__file__).resolve().parents[2] / "99-console-server.rules"
HUB_H = Path(__file__).resolve().parents[3] / "console-server-16/firmware/housekeeping/src/hub.h"
pytestmark = pytest.mark.skipif(not RULES.exists(), reason="not in the repo")
TOKEN = re.compile(r'([A-Z]+)(?:\{([^}]+)\})?(==|!=|\+=|=)"([^"]*)"')


def like(value, pattern):
    """udev patterns: shell wildcards, with | between alternatives."""
    return any(fnmatchcase(value, p) for p in pattern.split("|"))


def names(env, parents, kernel="ttyUSB0"):
    env, links, goto = dict(env), [], None
    for line in RULES.read_text().splitlines():
        if not line or line[0] == "#":
            continue
        toks = TOKEN.findall(line)
        assert ", ".join(f'{k}{"{" + a + "}" if a else ""}{o}"{v}"' for k, a, o, v in toks) == line
        if goto:
            if toks[0][0] == "LABEL" and toks[0][3] == goto:
                goto = None
            continue
        own = {"SUBSYSTEM": "tty", "KERNEL": kernel}
        ok = all((like(env.get(a, "") if k == "ENV" else own[k], v)) == (o == "==")
                 for k, a, o, v in toks if o in ("==", "!=") and k in ("ENV", "SUBSYSTEM", "KERNEL"))
        up = [(k, a, v) for k, a, o, v in toks if o == "==" and k in ("KERNELS", "SUBSYSTEMS", "ATTRS")]
        ok = ok and (not up or any(all(like(p.get(a or k, ""), v) for k, a, v in up) for p in parents))
        if not ok:
            continue
        for k, a, o, v in toks:
            if k == "ENV" and o == "=":
                env[a] = v
            elif k == "SYMLINK":
                links.append(re.sub(r"\$env\{(\w+)\}", lambda m: env[m.group(1)], v))
            elif k == "GOTO":
                goto = v
    assert goto is None
    return links


def port(hub_path, cluster, channel, hub_serial=None, ft_serial=None, vendor="0403"):
    ft = f"{hub_path}.{cluster}"
    hub = {"KERNELS": hub_path, "SUBSYSTEMS": "usb"}
    if hub_serial:
        hub.update(manufacturer="TKOC Computer And Design", product="USB Console Server", serial=hub_serial)
    parents = [{"KERNELS": "ttyUSB0", "SUBSYSTEMS": "usb-serial"},
               {"KERNELS": f"{ft}:1.{channel}", "SUBSYSTEMS": "usb"},
               {"KERNELS": ft, "SUBSYSTEMS": "usb", "serial": ft_serial or ""}, hub,
               {"KERNELS": "usb1", "SUBSYSTEMS": "usb"}]
    env = {"ID_USB_VENDOR_ID": vendor, "ID_USB_INTERFACE_NUM": f"{channel:02d}"}
    if ft_serial:
        env["ID_USB_SERIAL_SHORT"] = ft_serial
    return names(env, parents)


ALL = [(b, k, j) for b in (1, 2, 3) for k in (1, 2, 3, 4) for j in range(4)]


@pytest.mark.parametrize("path", ["1-1", "1-1.3", "3-2"])
def test_number_from_the_hub(path):
    for b, k, j in ALL:
        assert port(path, k, j, hub_serial=f"HUB{b}") == [f"rs232/b{b}p{4 * (k - 1) + j + 1:02d}"]


def test_hub_wins_over_the_ftdi_serial():
    assert port("1-1.3", 2, 0, hub_serial="HUB2", ft_serial="HUB1-P2") == ["rs232/b2p05"]


def test_ftdi_serial_when_the_hub_has_no_number():
    for b, k, j in ALL:
        assert port("1-1.3", 1, j, ft_serial=f"HUB{b}-P{k}") == [f"rs232/b{b}p{4 * (k - 1) + j + 1:02d}"]


def test_other_adapters_get_no_name():
    assert port("1-1", 1, 0) == []
    assert port("1-1", 1, 0, ft_serial="FT123") == []
    assert port("1-1", 1, 0, hub_serial="HUB1", vendor="10c4") == []
    assert port("1-1", 1, 0, hub_serial="HUB4") == []


def test_same_strings_as_the_firmware():
    h = HUB_H.read_text()
    d = dict(re.findall(r'#define (HUB_\w+)\s+"([^"]*)"', h))
    for b in (1, 2, 3):
        assert (f'ATTRS{{manufacturer}}=="{d["HUB_MFR"]}", ATTRS{{product}}=="{d["HUB_PRODUCT"]}", '
                f'ATTRS{{serial}}=="{d["HUB_SERIAL"]}{b}"') in RULES.read_text()


# ---- Console Server 48
HUB48_H = Path(__file__).resolve().parents[3] / "console-server-48/firmware/housekeeping/src/hub.h"
DESIGN48 = Path(__file__).resolve().parents[3] / "console-server-48/tools/design.py"


def port48(hub_path, hub_port, tty, product="Console Server 48", serial="HUB1"):   # and Console Server 32
    chip = f"{hub_path}.{hub_port}"
    parents = [{"KERNELS": f"{chip}:1.0", "SUBSYSTEMS": "usb"}, {"KERNELS": chip, "SUBSYSTEMS": "usb"},
               {"KERNELS": hub_path, "SUBSYSTEMS": "usb", "manufacturer": "TKOC Computer And Design",
                "product": product, "serial": serial},
               {"KERNELS": "usb1", "SUBSYSTEMS": "usb"}]
    return names({"ID_USB_VENDOR_ID": "1a86"}, parents, kernel=f"ttyCH9344USB{tty}")


@pytest.mark.parametrize("path", ["1-1", "1-1.3", "3-2", "1-1.6"])
@pytest.mark.parametrize("first", [0, 3, 26])                   # the driver numbers the chips as they turn up
@pytest.mark.parametrize("ports", [48, 32])
def test_48_and_32_every_jack_as_on_the_schematic(path, first, ports):
    src = DESIGN48.read_text()
    uarts = eval(re.search(r"^UART_OF_JACK = (\(.*?\))", src, re.M)[1])
    hub_ports = eval(re.search(r"^HUB_PORT = (\{.*?\})", src, re.M)[1])
    seen = set()
    for c in range(1, ports // 8 + 1):
        for j, uart in enumerate(uarts):
            n = 8 * (c - 1) + j + 1                             # jack P01-P48 = serial1-serial48
            tty = 8 * (first + 6 - c) + uart
            assert port48(path, hub_ports[c], tty, product=f"Console Server {ports}") == [
                f"rs232/b{(n - 1) // 16 + 1}p{(n - 1) % 16 + 1:02d} rs232-{ports}/p{n:02d}"]
            seen.add(n)
    assert seen == set(range(1, ports + 1))


def test_48_only_on_our_board():
    assert port48("1-1", 6, 5, product="USB Console Server") == []
    assert port48("1-1", 6, 5, serial="HUB2") == []
    for path in ("1-1", "1-1.5", "1-1.7"):                      # a CH348 plugged into the sockets for the user
        for uart in range(8):
            assert port48(path, 7, uart) == port48(path, 7, uart, product="Console Server 32") == []      # J26
            assert port48(path, 5, uart, product="Console Server 32") == []                               # J27
    # a CH348 module on its own
    assert names({"ID_USB_VENDOR_ID": "1a86"}, [{"KERNELS": "1-1:1.0", "SUBSYSTEMS": "usb"}], kernel="ttyCH9344USB0") == []


def test_48_sockets_as_in_the_design():
    src = DESIGN48.read_text()
    assert re.search(r"^HUB_SOCKETS = \{1: 7\} if PORTS == 48 else \{1: 7, 2: 5\}", src, re.M)


def test_48_same_strings_as_the_firmware():
    d = re.findall(r'#define (HUB_\w+)\s+"([^"]*)"', HUB48_H.read_text())
    products = [v for k, v in d if k.startswith("HUB_PRODUCT")]
    d = dict(d)
    assert sorted(products) == ["Console Server 32", "Console Server 48"]
    for p in products:
        assert (f'ATTRS{{manufacturer}}=="{d["HUB_MFR"]}", ATTRS{{product}}=="{p}", '
                f'ATTRS{{serial}}=="{d["HUB_SERIAL"]}", ENV{{CONSOLE_BOARD}}="{p[-2:]}"') in RULES.read_text()
