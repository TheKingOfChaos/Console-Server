"""Write TKOC-CONSOLE-SERVER-MIB.txt from the list of objects the software uses, so the two cannot differ.

    python3 pi/snmp/gen_mib.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "web"))
from console_web.snmp_objects import GROUPS  # noqa: E402

HEAD = '''TKOC-CONSOLE-SERVER-MIB DEFINITIONS ::= BEGIN

-- Made by pi/snmp/gen_mib.py from pi/web/console_web/snmp_objects.py. Do not edit.

IMPORTS
    MODULE-IDENTITY, OBJECT-TYPE, Integer32, Gauge32, TimeTicks, enterprises
        FROM SNMPv2-SMI
    DisplayString
        FROM SNMPv2-TC
    MODULE-COMPLIANCE, OBJECT-GROUP
        FROM SNMPv2-CONF;

tkocConsoleServer MODULE-IDENTITY
    LAST-UPDATED "202612310000Z"
    ORGANIZATION "TKOC Computer And Design"
    CONTACT-INFO "https://github.com/TheKingOfChaos/Console-Server"
    DESCRIPTION
        "Console servers with 16 to 48 RS-232 ports on a Raspberry Pi, and
         Power Switch 16 and 32. All objects are read-only. An object that a board
         does not have is left out of its row. The readings are renewed
         every minute."
    REVISION "202612310000Z"
    DESCRIPTION "Power Switch 32: csPowerInputC and csPowerInputD."
    REVISION "202612270000Z"
    DESCRIPTION "First version."
    ::= { enterprises 63050 100 }
'''


def cap(s):
    return s[0].upper() + s[1:]


def syntax(o):
    if isinstance(o.syntax, dict):
        return "INTEGER { " + ", ".join(f"{n}({v})" for n, v in o.syntax.items()) + " }"
    return o.syntax


def wrap(text, width=66):
    lines, line = [], ""
    for w in text.split():
        if len(line) + len(w) + 1 > width:
            lines.append(line)
            line = ""
        line = (line + " " + w).strip()
    return ("\n         ").join(lines + [line])


def obj(o, parent, n, access="read-only", index=None):
    out = f"\n{o.name} OBJECT-TYPE\n    SYNTAX      {syntax(o)}\n"
    if o.units:
        out += f'    UNITS       "{o.units}"\n'
    out += f"    MAX-ACCESS  {access}\n    STATUS      current\n    DESCRIPTION\n        \"{wrap(o.text)}\"\n"
    if index:
        out += f"    INDEX       {{ {index} }}\n"
    return out + f"    ::= {{ {parent} {n} }}\n"


def mib():
    out, names = [HEAD], []
    for g, group in enumerate(GROUPS, 1):
        out.append(f"\n{group.name} OBJECT IDENTIFIER ::= {{ tkocConsoleServer {g} }}\n")
        for n, o in enumerate(group.scalars, 1):
            out.append(obj(o, group.name, n))
            names.append(o.name)
        t = group.table
        if not t:
            continue
        row = cap(t.entry)
        n = len(group.scalars) + 1
        out.append(f"\n{t.name} OBJECT-TYPE\n    SYNTAX      SEQUENCE OF {row}\n    MAX-ACCESS  not-accessible\n    STATUS      current\n"
                   f"    DESCRIPTION \"{t.text}\"\n    ::= {{ {group.name} {n} }}\n")
        out.append(f"\n{t.entry} OBJECT-TYPE\n    SYNTAX      {row}\n    MAX-ACCESS  not-accessible\n    STATUS      current\n"
                   f"    DESCRIPTION \"One row.\"\n    INDEX       {{ {t.columns[0].name} }}\n    ::= {{ {t.name} 1 }}\n")
        base = lambda o: "INTEGER" if isinstance(o.syntax, dict) else o.syntax.split(" (")[0]
        out.append(f"\n{row} ::= SEQUENCE {{\n" + ",\n".join(f"    {c.name:<24}{base(c)}" for c in t.columns) + "\n}\n")
        for i, c in enumerate(t.columns, 1):
            out.append(obj(c, t.entry, i, "not-accessible" if i == 1 else "read-only"))
            if i > 1:
                names.append(c.name)
    out.append(f"\ncsConformance OBJECT IDENTIFIER ::= {{ tkocConsoleServer {len(GROUPS) + 1} }}\n"
               "\ncsCompliance MODULE-COMPLIANCE\n    STATUS      current\n    DESCRIPTION \"What an agent has.\"\n    MODULE\n"
               "        MANDATORY-GROUPS { csObjects }\n    ::= { csConformance 1 }\n"
               "\ncsObjects OBJECT-GROUP\n    OBJECTS {\n" + ",\n".join("        " + n for n in names) +
               "\n    }\n    STATUS      current\n    DESCRIPTION \"All objects.\"\n    ::= { csConformance 2 }\n\nEND\n")
    return "".join(out)


if __name__ == "__main__":
    (HERE / "TKOC-CONSOLE-SERVER-MIB.txt").write_text(mib(), encoding="utf-8")
