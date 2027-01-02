#!/usr/bin/env python3
"""Set up the Console Server alerts in LibreNMS: a dynamic device group that every console server joins
(os = consoleserver) and alert rules mapped to that group, so each one added gets them.

    python librenms/alert_rules.py --url http://localhost:8070 --token-file secret/librenms_token
        [--exclude-boards-from-global [--drop-legacy-timing]] [--dry-run]

Run it again whenever you like: it creates what is missing, puts back a rule or the group when it
differs, and otherwise writes nothing. It needs an API token of a LibreNMS admin (Settings -> API);
the token is read from the file (or LIBRENMS_TOKEN) and never printed.

--exclude-boards-from-global: rules that apply to every device (LibreNMS's collection rules, as
"State Sensor Critical") are changed to "every device except the Console Server group", so a
board problem alerts once, from the board rules. A rule mapped to devices, groups or locations is
left alone. LibreNMS's API cannot keep a rule's legacy timing (the delay, interval, count and mute
the collection rules have): an update writes the rule's settings anew. Such a rule is skipped, with
what would be lost, unless --drop-legacy-timing is given too.

Python standard library only. Docs: docs/librenms.md. The same program as in the RF-Power-Monitor project.
"""

import argparse
import copy
import json
import os
import sys
import urllib.error
import urllib.request

OS_NAME = "consoleserver"
GROUP_NAME = "Console Server"
GROUP_DESC = "Every console server (os consoleserver); joined automatically when one is added"
PREFIX = GROUP_NAME + ": "
LEGACY_TIMING = ("delay", "interval", "count", "mute")


def cond(field, operator, value, type_="string", input_="text"):
    """One condition of a LibreNMS query builder rule."""
    return {"id": field, "field": field, "type": type_, "input": input_, "operator": operator, "value": value}


def builder(*conditions, condition="AND"):
    """A query builder rule (or a nested group of conditions)."""
    return {"condition": condition, "rules": list(conditions), "valid": True}


DEVICE_UP = cond("macros.device_up", "equal", "1", "integer", "radio")

GROUP_RULE = builder(cond("devices.os", "equal", OS_NAME))

def _state(name, value):
    return builder(cond("state_indexes.state_name", "equal", name), cond("sensors.sensor_current", "equal", value),
                   cond("sensors.sensor_alert", "equal", "1"), DEVICE_UP)


# The rules. The sensors are named by state_name and index from librenms/os_discovery/consoleserver.yaml
# (checked by librenms/test/test_librenms.py).
BOARD_RULES = [
    {"name": PREFIX + "device down", "severity": "critical",
     "notes": "The console server answers neither ping nor SNMP.",
     "builder": builder(cond("macros.device_down", "equal", "1", "integer", "radio"))},
    {"name": PREFIX + "board not answering", "severity": "critical",
     "notes": "Board 1, or a board that was there since the Raspberry Pi started, does not answer (csBoardStatus).",
     "builder": _state("csBoardStatus", "3")},
    {"name": PREFIX + "24 V supply lost", "severity": "critical",
     "notes": "One of the two 24 V supplies of a board is gone. The other one still feeds it (csBoardFeedStatus).",
     "builder": _state("csBoardFeedStatus", "2")},
    {"name": PREFIX + "voltage out of range", "severity": "critical",
     "notes": "24 V, 5 V or 3.3 V of a board is outside its limits.",
     "builder": builder(builder(cond("state_indexes.state_name", "equal", "csBoard24VStatus"),
                                cond("state_indexes.state_name", "equal", "csBoard5VStatus"),
                                cond("state_indexes.state_name", "equal", "csBoard33VStatus"), condition="OR"),
                        cond("sensors.sensor_current", "greater", "1"),
                        cond("sensors.sensor_alert", "equal", "1"), DEVICE_UP)},
    {"name": PREFIX + "console service down", "severity": "critical",
     "notes": "conserver does not answer: no console port works (csPortsStatus).",
     "builder": _state("csPortsStatus", "3")},
    {"name": PREFIX + "console ports missing", "severity": "warning",
     "notes": "One or more ports of a board are not open, for example after a USB fault (csPortsStatus).",
     "builder": _state("csPortsStatus", "2")},
    {"name": PREFIX + "power board fault", "severity": "critical",
     "notes": "A Power Switch has a fault, low 24 V, or does not answer (csPowerStatus).",
     "builder": builder(cond("state_indexes.state_name", "equal", "csPowerStatus"),
                        cond("sensors.sensor_current", "greater", "1"),
                        cond("sensors.sensor_alert", "equal", "1"), DEVICE_UP)},
    {"name": PREFIX + "power input at its limit", "severity": "warning",
     "notes": "An input of a Power Switch 16 is at its current limit: no more outputs are turned on there.",
     "builder": _state("csPowerLimitStatus", "2")},
    {"name": PREFIX + "power output off", "severity": "critical",
     "notes": "An output with Alert on fault ticked has no power although the board wants it on: current limit, relay driver, "
              "or it never came on. It waits until the board has had time to turn its outputs on one by one after a power cut "
              "(at least 3 readings in a row). See the troubleshooting for Power Switch 16 (power-16/docs/troubleshooting.md) "
              "or 32 (power-32/docs/troubleshooting.md).",
     "builder": _state("csOutputState", "3")},
    {"name": PREFIX + "Raspberry Pi too hot", "severity": "warning",
     "notes": "The processor of the Raspberry Pi is above the high limit of its sensor.",
     "builder": builder(cond("sensors.sensor_index", "begins_with", "csCpuTemperature."),
                        cond("sensors.sensor_current", "greater", "`sensors.sensor_limit`"),
                        cond("sensors.sensor_alert", "equal", "1"), DEVICE_UP)},
    {"name": PREFIX + "readings stopped", "severity": "warning",
     "notes": "The values are old: console-snmp.service on the Raspberry Pi has stopped (csReadingAge).",
     "builder": builder(cond("sensors.sensor_index", "begins_with", "csReadingAge."),
                        cond("sensors.sensor_current", "greater", "`sensors.sensor_limit`"),
                        cond("sensors.sensor_alert", "equal", "1"), DEVICE_UP)},
]


class ApiError(Exception):
    """A LibreNMS API call that did not succeed: HTTP status and LibreNMS's message (never the token)."""

    def __init__(self, status, message):
        super().__init__("HTTP %s: %s" % (status, message))
        self.status = status


class Api:
    """LibreNMS API v0 with an X-Auth-Token."""

    def __init__(self, url, token):
        self.base = url.rstrip("/") + "/api/v0/"
        self._token = token

    def call(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"X-Auth-Token": self._token, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                text = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            raise ApiError(e.code, self._message(e.read().decode("utf-8", "replace"))) from None
        except urllib.error.URLError as e:
            raise ApiError("-", "cannot reach %s: %s" % (self.base, e.reason)) from None
        try:
            return json.loads(text) if text else {}
        except ValueError:
            raise ApiError("-", "not JSON from %s%s" % (self.base, path)) from None

    def _message(self, text):
        try:
            msg = json.loads(text).get("message", text)
        except (ValueError, AttributeError):
            msg = text
        msg = msg if isinstance(msg, str) else json.dumps(msg)
        return msg.replace(self._token, "<token>")[:300]


def _strip_valid(b):
    """A builder without what LibreNMS adds ("valid", and "joins" on a device group's rules), for comparing."""
    b = copy.deepcopy(b) or {}
    b.pop("valid", None)
    b.pop("joins", None)
    for c in b.get("rules", []):
        if "rules" in c:
            c.update(_strip_valid(c))
    return b


def _legacy_timing(rule):
    """The legacy timing an update would drop, as text ("" when there is none that matters)."""
    extra = rule.get("extra") or {}
    parts = []
    if extra.get("delay"):
        parts.append("delay %s s" % extra["delay"])
    if extra.get("interval"):
        parts.append("interval %s s" % extra["interval"])
    if extra.get("count") not in (None, -1, "-1"):
        parts.append("count %s" % extra["count"])
    if extra.get("mute"):
        parts.append("mute")
    return ", ".join(parts)


def _put_body(rule, **changes):
    """A PUT for an existing rule that keeps what the API lets us keep."""
    extra = rule.get("extra") or {}
    override = (extra.get("options") or {}).get("override_query")
    body = {"rule_id": rule["id"], "name": rule["name"], "severity": rule["severity"],
            "builder": rule["builder"], "disabled": rule.get("disabled", 0), "notes": rule.get("notes") or "",
            "invert_map": bool(rule.get("invert_map")), "devices": list(rule.get("devices") or []),
            "groups": list(rule.get("groups") or []), "locations": list(rule.get("locations") or [])}
    for k in ("invert", "recovery", "acknowledgement"):
        if k in extra:
            body[k] = bool(extra[k])
    if override in ("on", True):
        body["override_query"] = "on"
        body["adv_query"] = rule.get("query")
    for k in ("proc", "notify_per_entity", "max_entities"):
        if rule.get(k) is not None:
            body[k] = rule[k]
    body.update(changes)
    return body


class _Run:
    def __init__(self, api, dry_run, drop_legacy_timing):
        self.api = api
        self.dry = dry_run
        self.drop = drop_legacy_timing

    def say(self, item, text):
        print("%s: %s" % (item, text))

    def write(self, method, path, body):
        if not self.dry:
            return self.api.call(method, path, body)
        return {}

    def group(self):
        """The group's id (None in a dry run that would create it)."""
        try:
            groups = self.api.call("GET", "devicegroups").get("groups", [])
        except ApiError as e:
            if e.status != 404:  # LibreNMS answers 404 when there is no group at all
                raise
            groups = []
        want = {"type": "dynamic", "desc": GROUP_DESC, "rules": json.dumps(GROUP_RULE)}
        have = next((g for g in groups if g.get("name") == GROUP_NAME), None)
        if have is None:
            r = self.write("POST", "devicegroups", dict(want, name=GROUP_NAME))
            self.say("group " + GROUP_NAME, "would create" if self.dry else "created (id %s)" % r.get("id"))
            return r.get("id")
        rules = have.get("rules")
        rules = json.loads(rules) if isinstance(rules, str) else rules
        if (have.get("type"), have.get("desc"), _strip_valid(rules)) == ("dynamic", GROUP_DESC,
                                                                         _strip_valid(GROUP_RULE)):
            self.say("group " + GROUP_NAME, "unchanged (id %s)" % have["id"])
        else:
            self.write("PATCH", "devicegroups/" + GROUP_NAME, want)
            self.say("group " + GROUP_NAME, "would update" if self.dry else "updated (id %s)" % have["id"])
        return have["id"]

    def board_rule(self, want, existing, gid):
        have = next((r for r in existing if r["name"] == want["name"]), None)
        groups = [gid] if gid is not None else []
        if have is None:
            body = dict(want, disabled=0, devices=["-1"], groups=groups, invert_map=False, invert=False,
                        recovery=True, acknowledgement=True)
            self.write("POST", "rules", body)
            self.say(want["name"], "would create" if self.dry else "created")
            return
        extra = have.get("extra") or {}
        same = (have["severity"] == want["severity"] and _strip_valid(have["builder"]) ==
                _strip_valid(want["builder"]) and (have.get("notes") or "") == want["notes"] and
                not have.get("disabled") and not have.get("invert_map") and have.get("groups") == groups and
                not have.get("devices") and not have.get("locations") and extra.get("recovery") is True and
                extra.get("acknowledgement") is True and not extra.get("invert"))
        if same:
            self.say(want["name"], "unchanged")
            return
        lost = _legacy_timing(have)
        if lost and not self.drop:
            self.say(want["name"], "skipped: it differs, but an update would drop its %s "
                                   "(--drop-legacy-timing to update it anyway)" % lost)
            return
        body = _put_body(have, severity=want["severity"], builder=want["builder"], notes=want["notes"],
                         disabled=0, invert_map=False, devices=[], groups=groups, locations=[], invert=False,
                         recovery=True, acknowledgement=True)
        self.write("PUT", "rules", body)
        self.say(want["name"], "would update" if self.dry else "updated")

    def exclude(self, rule, gid):
        """Make a rule for every device (or every device but some) skip the group."""
        name = "global rule " + rule["name"]
        groups = list(rule.get("groups") or [])
        if rule.get("invert_map"):
            if gid in groups:
                self.say(name, "unchanged (boards already excluded)")
                return
        elif groups or rule.get("devices") or rule.get("locations"):
            return  # mapped to some devices: not a global rule
        lost = _legacy_timing(rule)
        if lost and not self.drop:
            self.say(name, "skipped: excluding the boards would drop its %s (LibreNMS's API cannot keep it; "
                           "--drop-legacy-timing to exclude anyway)" % lost)
            return
        groups = groups + ([gid] if gid is not None else [])
        self.write("PUT", "rules", _put_body(rule, invert_map=True, groups=groups))
        self.say(name, "would exclude the boards" if self.dry else "boards excluded")


def apply(api, exclude_globals=False, drop_legacy_timing=False, dry_run=False):
    """Create or update the group and the board rules; optionally exclude the boards from global rules."""
    run = _Run(api, dry_run, drop_legacy_timing)
    gid = run.group()
    existing = api.call("GET", "rules").get("rules", [])
    for want in BOARD_RULES:
        run.board_rule(want, existing, gid)
    if exclude_globals:
        ours = {r["name"] for r in BOARD_RULES}
        for rule in existing:
            if rule["name"] not in ours:
                run.exclude(rule, gid)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--url", default=os.environ.get("LIBRENMS_URL"), help="LibreNMS, e.g. http://localhost:8070")
    p.add_argument("--token-file", help="file holding an admin API token (else LIBRENMS_TOKEN)")
    p.add_argument("--exclude-boards-from-global", action="store_true",
                   help="rules for every device skip the Console Server group")
    p.add_argument("--drop-legacy-timing", action="store_true",
                   help="also update rules whose legacy delay/interval/count/mute the API would drop")
    p.add_argument("--dry-run", action="store_true", help="show what would change, change nothing")
    a = p.parse_args(argv)
    if not a.url:
        p.error("--url (or LIBRENMS_URL) is required")
    if a.token_file:
        with open(a.token_file, encoding="utf-8") as f:
            token = f.read().strip()
    else:
        token = os.environ.get("LIBRENMS_TOKEN", "").strip()
    if not token:
        p.error("no API token: --token-file or LIBRENMS_TOKEN")
    try:
        apply(Api(a.url, token), exclude_globals=a.exclude_boards_from_global,
              drop_legacy_timing=a.drop_legacy_timing, dry_run=a.dry_run)
    except ApiError as e:
        print("LibreNMS API error: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
