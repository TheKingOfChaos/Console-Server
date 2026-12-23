"""Strict input validation. Each function returns the cleaned value or raises ValueError
with a user-facing message. Patterns use fullmatch (never `$`, which accepts a trailing newline)."""
import ipaddress
import re

BAUDS = (1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200, 230400)

_HOST = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
_IPV4 = re.compile(r"(\d{1,3})(\.\d{1,3}){3}")
_CIDR = re.compile(r"(\d{1,3})(\.\d{1,3}){3}/\d{1,2}")
_PORT = re.compile(r"serial([1-9]|[1-3][0-9]|4[0-8])")
_LABEL = re.compile(r"[A-Za-z0-9 ._/-]*")
_COMMUNITY = re.compile(r"[A-Za-z0-9._-]{6,32}")
_V3USER = re.compile(r"[A-Za-z0-9._-]{1,32}")
_V3PASS = re.compile(r"[A-Za-z0-9._~!@%^*+=:,/-]{8,64}")
_SNMP_BAD = set('"') | set(chr(92)) | set(';{}')


def _str(s, what):
    if not isinstance(s, str):
        raise ValueError(f"{what} must be text")
    return s


def hostname(s):
    s = _str(s, "Hostname").lower()
    if not _HOST.fullmatch(s):
        raise ValueError("Hostname must be 1-63 characters: letters, digits and hyphens, "
                         "not starting or ending with a hyphen")
    return s


def ipv4(s):
    s = _str(s, "IP address")
    if not _IPV4.fullmatch(s):
        raise ValueError("Not a valid IPv4 address")
    try:
        return ipaddress.IPv4Address(s)
    except ValueError:
        raise ValueError("Not a valid IPv4 address") from None


def ipv4_cidr(s):
    s = _str(s, "Address")
    if not _CIDR.fullmatch(s):
        raise ValueError("Address must look like 192.168.1.10/24")
    try:
        iface = ipaddress.IPv4Interface(s)
    except ValueError:
        raise ValueError("Address must look like 192.168.1.10/24") from None
    if not 8 <= iface.network.prefixlen <= 30:
        raise ValueError("Prefix length must be between 8 and 30")
    return iface


def dns_list(items):
    if not isinstance(items, list):
        raise ValueError("DNS servers must be a list")
    if len(items) > 3:
        raise ValueError("At most 3 DNS servers")
    return [ipv4(i) for i in items]


def port_name(s):
    s = _str(s, "Port")
    if not _PORT.fullmatch(s):
        raise ValueError("Port must be serial1 to serial48")
    return s


def baud(n):
    if isinstance(n, bool) or not isinstance(n, int) or n not in BAUDS:
        raise ValueError("Baud rate must be one of " + ", ".join(map(str, BAUDS)))
    return n


def label(s):
    s = _str(s, "Label")
    if len(s) > 32 or not _LABEL.fullmatch(s):
        raise ValueError("Label: up to 32 characters, letters, digits, space and . _ / -")
    return s


def snmp_text(s):
    s = _str(s, "Text")
    if len(s) > 64 or not all(0x20 <= ord(c) <= 0x7E for c in s) or any(c in _SNMP_BAD for c in s):
        raise ValueError('Text: up to 64 printable ASCII characters, without " \\ ; { }')
    return s


def community(s):
    s = _str(s, "Community")
    if not _COMMUNITY.fullmatch(s):
        raise ValueError("Community: 6-32 characters, letters, digits and . _ -")
    return s


def snmp_v3_user(s):
    s = _str(s, "SNMPv3 user")
    if not _V3USER.fullmatch(s):
        raise ValueError("SNMPv3 user: 1-32 characters, letters, digits and . _ -")
    return s


def snmp_v3_pass(s):
    s = _str(s, "SNMPv3 password")
    if not _V3PASS.fullmatch(s):
        raise ValueError("SNMPv3 password: 8-64 characters, letters, digits and . _ ~ ! @ % ^ * + = : , / -")
    return s


def source_net(s):
    s = _str(s, "Source network")
    if not (_CIDR.fullmatch(s) or _IPV4.fullmatch(s)):
        raise ValueError("Source must be an IPv4 address or network like 10.0.0.0/24")
    try:
        return ipaddress.IPv4Network(s, strict=True)
    except ValueError:
        raise ValueError("Source must be an IPv4 address or network like 10.0.0.0/24") from None


def rollback_seconds(n):
    if isinstance(n, bool) or not isinstance(n, int) or not 60 <= n <= 600:
        raise ValueError("Rollback time must be 60-600 seconds")
    return n
