"""The objects of TKOC-CONSOLE-SERVER-MIB. The order is the numbering: only add at the end of a list, never
move or remove. Then run pi/snmp/gen_mib.py. (Scalars come before the table, so a new scalar would renumber the
table: put it in a new group.)"""
from dataclasses import dataclass

BASE = (1, 3, 6, 1, 4, 1, 63050, 100)
OK_BAD = {"ok": 1, "bad": 2}
TEXT = "DisplayString"


@dataclass(frozen=True)
class Obj:
    name: str
    syntax: object      # MIB type, or {name: number}
    text: str
    units: str = ""


@dataclass(frozen=True)
class Table:
    name: str
    entry: str
    text: str
    columns: tuple      # the first one is the index


@dataclass(frozen=True)
class Group:
    name: str
    scalars: tuple
    table: Table | None = None


GROUPS = (
    Group("csSystem", (
        Obj("csModel", TEXT, "Model: CON0116, CON0132 or CON0148 for 16, 32 or 48 ports. Empty when no board is found."),
        Obj("csReadingAge", "Gauge32", "Age of all other values. Above 300 the program that reads them has stopped.", "seconds"),
        Obj("csCpuTemperature", "Integer32", "Temperature of the Raspberry Pi's processor.", "0.1 degrees Celsius"),
        Obj("csPiSupply", {"ok": 1, "underVoltage": 2}, "The 5 V supply as the Raspberry Pi sees it, at this moment."),
    )),
    Group("csPorts", (
        Obj("csPortsStatus", {"ok": 1, "someDown": 2, "serviceDown": 3},
            "All ports of the boards present are open; one or more are not; or the console service (conserver) does not answer."),
        Obj("csPortsTotal", "Gauge32", "Console ports of the boards present."),
        Obj("csPortsUp", "Gauge32", "Console ports that conserver has open. It says nothing about the device at the other end."),
        Obj("csPortsInUse", "Gauge32", "Console ports with at least one user connected now."),
    ), Table("csPortTable", "csPortEntry", "The console ports.", (
        Obj("csPortIndex", "Integer32 (1..48)", "Port number, as in serial5."),
        Obj("csPortName", TEXT, "Name of the port, for example serial5."),
        Obj("csPortLabel", TEXT, "The name given on the Ports page, or empty."),
        Obj("csPortStatus", {"up": 1, "down": 2, "unknown": 3}, "Open in conserver or not."),
        Obj("csPortBaud", "Gauge32", "Speed.", "bit/s"),
        Obj("csPortUsers", "Gauge32", "Users connected now."),
    ))),
    Group("csBoards", (), Table("csBoardTable", "csBoardEntry", "The console server boards.", (
        Obj("csBoardIndex", "Integer32 (1..3)", "Board number."),
        Obj("csBoardStatus", {"ok": 1, "problem": 2, "notAnswering": 3},
            "Sum of the other states of the board. notAnswering: board 1, or a board that was there since the Raspberry Pi started."),
        Obj("csBoardRevision", TEXT, "Revision of the board, for example D."),
        Obj("csBoardFirmware", TEXT, "Firmware of the board, for example 0x07."),
        Obj("csBoardSerial", TEXT, "Serial number, for example TKOC-D-0001."),
        Obj("csBoardUptime", "TimeTicks", "Time since the processor on the board started."),
        Obj("csBoard24VStatus", {"ok": 1, "low": 2, "high": 3}, "24 V: ok from 20 to 28 V."),
        Obj("csBoard5VStatus", OK_BAD, "5 V: ok from 4.75 to 5.35 V."),
        Obj("csBoard33VStatus", OK_BAD, "3.3 V: ok from 3.14 to 3.47 V."),
        Obj("csBoardFeedStatus", {"ok": 1, "lost": 2}, "lost: one of the two 24 V supplies of the board was on and is gone. Only on boards that measure it."),
        Obj("csBoardMeterStatus", OK_BAD, "The measuring chips of the board answer, and their values fit together."),
        Obj("csBoard24V", "Integer32", "24 V rail.", "mV"),
        Obj("csBoard5V", "Integer32", "5 V rail.", "mV"),
        Obj("csBoard5VCurrent", "Integer32", "Current of the 5 V rail.", "mA"),
        Obj("csBoard33V", "Integer32", "3.3 V rail.", "mV"),
        Obj("csBoard33VCurrent", "Integer32", "Current of the 3.3 V rail.", "mA"),
        Obj("csBoardInputCurrent", "Integer32", "Current of the 24 V input. Only on boards that measure it.", "mA"),
        Obj("csBoardInputPower", "Integer32", "Power of the 24 V input. Only on boards that measure it.", "mW"),
    ))),
    Group("csPower", (), Table("csPowerTable", "csPowerEntry", "Power Switch 16 and Power Switch 32 boards.", (
        Obj("csPowerIndex", "Integer32 (1..4)", "Board number. A Power Switch 32 is one row: 1 or 3."),
        Obj("csPowerStatus", {"ok": 1, "problem": 2, "notAnswering": 3},
            "problem: its 24 V supply is low, a relay driver has a fault, or half of a Power Switch 32 does not answer. notAnswering: a board that was seen before."),
        Obj("csPowerLimitStatus", {"ok": 1, "reached": 2}, "reached: an input is at its current limit, and no more outputs are turned on there."),
        Obj("csPowerFirmware", TEXT, "Firmware of the board."),
        Obj("csPowerInputA", "Integer32", "Current of input A (outputs 1 to 8).", "mA"),
        Obj("csPowerInputB", "Integer32", "Current of input B (outputs 9 to 16).", "mA"),
        Obj("csPowerLimit", "Integer32", "The current limit that is set for each input.", "mA"),
        Obj("csPowerOutputsOn", "Gauge32", "Outputs that are on."),
        Obj("csPower24V", "Integer32", "The 24 V supply of the board.", "mV"),
        Obj("csPowerInputC", "Integer32", "Current of input C (outputs 17 to 24). Only on Power Switch 32.", "mA"),
        Obj("csPowerInputD", "Integer32", "Current of input D (outputs 25 to 32). Only on Power Switch 32.", "mA"),
    ))),
    Group("csOutputs", (), Table("csOutputTable", "csOutputEntry", "The outputs of the Power Switch boards that are present.", (
        Obj("csOutputIndex", "Integer32 (1..432)", "board * 100 + output, e.g. 107 = board 1, output 7."),
        Obj("csOutputBoard", "Integer32 (1..4)", "Board number."),
        Obj("csOutputNumber", "Integer32 (1..32)", "Output number on the board."),
        Obj("csOutputName", TEXT, "Name of the output."),
        Obj("csOutputState", {"on": 1, "off": 2, "offAlert": 3},
            "offAlert: Alert when off is ticked, and the board has wanted the output on without power, outside a power cycle, for longer than the board needs to turn its outputs on one by one after a power cut (at least 3 readings in a row, 2 minutes or more; longer with a long wait after a power cut or a long time between two outputs). off: also switched off on purpose."),
    ))),
)


def _oids():
    out = {}
    for g, group in enumerate(GROUPS, 1):
        for n, o in enumerate(group.scalars, 1):
            out[o.name] = (BASE + (g, n), o)
        if group.table:
            for n, o in enumerate(group.table.columns, 1):
                out[o.name] = (BASE + (g, len(group.scalars) + 1, 1, n), o)
    return out


OIDS = _oids()      # name -> (OID without index, Obj)
