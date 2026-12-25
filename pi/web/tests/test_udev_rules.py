"""99-console-server.rules, run by a small evaluator with udev's rule that all parent matches of one line
(KERNELS, SUBSYSTEMS, ATTRS) must hit the same device."""
import re
from fnmatch import fnmatchcase
from pathlib import Path

import pytest

RULES = Path(__file__).resolve().parents[2] / "99-console-server.rules"
HUB_H = Path(__file__).resolve().parents[3] / "firmware/housekeeping/src/hub.h"
pytestmark = pytest.mark.skipif(not RULES.exists(), reason="not in the repo")
TOKEN = re.compile(r'([A-Z]+)(?:\{([^}]+)\})?(==|!=|\+=|=)"([^"]*)"')


def names(env, parents):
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
        own = {"SUBSYSTEM": "tty"}
        ok = all((fnmatchcase(env.get(a, "") if k == "ENV" else own[k], v)) == (o == "==")
                 for k, a, o, v in toks if o in ("==", "!=") and k in ("ENV", "SUBSYSTEM"))
        up = [(k, a, v) for k, a, o, v in toks if o == "==" and k in ("KERNELS", "SUBSYSTEMS", "ATTRS")]
        ok = ok and (not up or any(all(fnmatchcase(p.get(a or k, ""), v) for k, a, v in up) for p in parents))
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
