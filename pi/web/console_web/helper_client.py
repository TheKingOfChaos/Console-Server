"""Web-side client for the root helper (the only privileged path)."""
import json
import subprocess


class HelperError(Exception):
    pass


def run(verb, payload, settings):
    try:
        proc = subprocess.run(["sudo", "-n", str(settings.helper), verb],
                              input=json.dumps(payload), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise HelperError(f"helper could not run: {type(e).__name__}") from None
    if proc.returncode != 0:
        lines = proc.stderr.strip().splitlines()
        raise HelperError(lines[-1] if lines else f"helper failed ({proc.returncode})")
    try:
        out = json.loads(proc.stdout or "{}")
    except ValueError:
        raise HelperError("helper returned invalid output") from None
    if not isinstance(out, dict):
        raise HelperError("helper returned invalid output")
    return out
