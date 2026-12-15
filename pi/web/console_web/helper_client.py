"""Web-side client for the root helper (the only privileged path)."""
import json
import subprocess


class HelperError(Exception):
    """returncode: the helper's exit status (2 = bad input), None if it never ran or replied badly."""

    def __init__(self, message="", returncode=None):
        super().__init__(message)
        self.returncode = returncode


def run(verb, payload, settings):
    try:
        proc = subprocess.run(["sudo", "-n", str(settings.helper), verb],
                              input=json.dumps(payload), capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise HelperError(f"helper could not run: {type(e).__name__}") from None
    if proc.returncode != 0:
        lines = proc.stderr.strip().splitlines()
        raise HelperError(lines[-1] if lines else f"helper failed ({proc.returncode})",
                          returncode=proc.returncode)
    try:
        out = json.loads(proc.stdout or "{}")
    except ValueError:
        raise HelperError("helper returned invalid output") from None
    if not isinstance(out, dict):
        raise HelperError("helper returned invalid output")
    return out
