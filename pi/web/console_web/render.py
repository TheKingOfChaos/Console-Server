"""Config rendering for conserver, snmpd, lldpd and /etc/hosts. Inputs are re-validated."""
from dataclasses import dataclass, field

from . import identity, portnames, validate
from .snmp_objects import BASE

_HEAD = '# conserver: one console per RS-232 jack, serial1-serial48 (board 1 = serial1-16, see 99-console-server.rules).\n# Default 9600 8N1, no flow control. Change one port with e.g.:  console serial3 { baud 115200; }\n# Every port is logged to /var/log/conserver/<name>.log all the time.\n\nconfig * {\n\treinitcheck 1;\n}\n\ndefault full {\n\trw *;\n}\n\ndefault * {\n\tmaster localhost;\n\tlogfile /var/log/conserver/&.log;\n\ttimestamp 1hab;\n\tinclude full;\n}\n\ndefault rs232 {\n\ttype device;\n\tbaud 9600;\n\tparity none;\n\tbreak 1;\n}\n\n'

_TAIL = '# Only local users (log in to the Pi over SSH, then run `console`). SSH is the gate,\n# so localhost is trusted and needs no conserver password.\naccess * {\n\ttrusted 127.0.0.1;\n}\n'

MIB = "." + ".".join(map(str, BASE))
ENTITY_MIB = ".1.3.6.1.2.1.47.1.1.1"
PASS = "/usr/local/bin/console-snmp-pass"


@dataclass
class SnmpConfig:
    enabled: bool = False
    v2c_enabled: bool = False
    v3_enabled: bool = False
    sys_name: str = ""
    location: str = ""
    contact: str = ""
    sys_descr: str = ""  # the resolved device description; "" = automatic without a model
    community: str = ""
    sources: list = field(default_factory=list)
    v3_user: str = ""
    v3_auth_pass: str = ""
    v3_priv_pass: str = ""


def conserver_cf(ports):
    if not isinstance(ports, dict):
        raise ValueError("ports must be an object")
    clean = {}
    for name, p in ports.items():
        name = validate.port_name(name)
        if not isinstance(p, dict):
            raise ValueError("port settings must be an object")
        clean[name] = (validate.label(p.get("label", "")), validate.baud(p.get("baud", 9600)))
    out = [_HEAD]
    for name in portnames.ALL:
        lab, bd = clean.get(name, ("", 9600))
        out.append(f"# Board {portnames.board(name)}, jack P{portnames.jack(name):02d}\n")
        if lab:
            out.append(f"# {lab}\n")
        extra = f" baud {bd};" if bd != 9600 else ""
        out.append(f"console {name} {{ include rs232;{extra} device /dev/rs232/{portnames.device(name)}; }}\n")
    out.append("\n")
    out.append(_TAIL)
    return "".join(out)


def snmpd_conf(cfg):
    """The complete /etc/snmp/snmpd.conf. Nothing else is rendered: no default
    community, no views, no includeDir."""
    lines = ["# Managed by console-web. Changes are overwritten.",
             "agentaddress udp:161,udp6:161" if cfg.enabled else "agentaddress 127.0.0.1,[::1]",
             # The console server, not the Pi: our own object ID (LibreNMS knows the device by it) and description.
             f"sysObjectID {MIB}",
             "sysDescr " + (validate.snmp_text(cfg.sys_descr) or identity.description("", ""))]
    if cfg.sys_name:
        lines.append("sysName " + validate.snmp_text(cfg.sys_name))
    if cfg.location:
        lines.append("sysLocation " + validate.snmp_text(cfg.location))
    if cfg.contact:
        lines.append("sysContact " + validate.snmp_text(cfg.contact))
    if cfg.enabled and cfg.v2c_enabled:
        comm = validate.community(cfg.community)
        for src in cfg.sources:
            lines.append(f"rocommunity {comm} {validate.source_net(src)}")
    if cfg.enabled and cfg.v3_enabled:
        user = validate.snmp_v3_user(cfg.v3_user)
        auth = validate.snmp_v3_pass(cfg.v3_auth_pass)
        priv = validate.snmp_v3_pass(cfg.v3_priv_pass)
        lines.append(f'createUser {user} SHA "{auth}" AES "{priv}"')
        lines.append(f"rouser {user} authPriv")
    # Board voltages, ports and power (TKOC-CONSOLE-SERVER-MIB), and the boards in ENTITY-MIB.
    lines += [f"pass_persist {MIB} {PASS}", f"pass_persist {ENTITY_MIB} {PASS}"]
    # Always on, so lldpd (-x) can attach and serve LLDP-MIB whenever snmpd runs.
    lines += ["master agentx", "agentXSocket unix:/var/agentx/master",
              "agentXPerms 0660 0550 root _lldpd"]
    return "\n".join(lines) + "\n"


def lldpd_conf(cfg):
    """/etc/lldpd.d/console-web.conf: announce on eth0 only, with eth0's management address and
    the device description (the SNMP sysDescr).
    The LLDP-MED inventory, if sent, names the console server, not the Pi."""
    desc = validate.snmp_text(cfg.get("description"))
    model = validate.snmp_text(cfg.get("model"))
    lines = ["# Managed by console-web. Changes are overwritten.",
             "configure system interface pattern eth0",
             # the management address too: eth0's first IPv4 and IPv6, never wlan0 or a dongle
             "configure system ip management pattern eth0",
             f'configure system description "{desc}"',
             f'configure inventory manufacturer "{identity.MANUFACTURER}"']
    if model:
        lines.append(f'configure inventory model "{model}"')
    lines.append('configure inventory software-revision "Linux"')
    lines.append("configure system capabilities enabled station")  # not the Pi's wlan0
    return "\n".join(lines) + "\n"


def lldpd_default(agentx):
    """/etc/default/lldpd: eth0 only; the AgentX subagent (-x) only while SNMP is enabled, since
    with snmpd stopped lldpd would log a failed AgentX connect every 15 s."""
    args = "-x -I eth0" if agentx else "-I eth0"
    return f'# Managed by console-web. Changes are overwritten.\nDAEMON_ARGS="{args}"\n'


def hosts_file(old, hostname):
    hostname = validate.hostname(hostname)
    new_line = f"127.0.1.1\t{hostname}"
    out, done = [], False
    for line in old.splitlines():
        if line.split(None, 1)[:1] == ["127.0.1.1"]:
            if not done:
                out.append(new_line)
                done = True
            continue
        out.append(line)
    if not done:
        out.append(new_line)
    return "\n".join(out) + "\n"
