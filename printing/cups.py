"""Read only the queue names, model descriptions and option lists needed locally."""
import re
import subprocess
from .capabilities import resolve


def discover(run):
    found = {}
    for line in run('lpstat', '-v').splitlines():
        match = re.match(r'device for ([\w.][\w.\-]*):', line)
        if not match:
            continue
        queue = match[1]
        try:
            listing = run('lpoptions', '-p', queue, '-l')
        except (ValueError, subprocess.TimeoutExpired):
            listing = ''
        model = ''
        try:
            options = run('lpoptions', '-p', queue)
            match = re.search(r"""printer-make-and-model=(?:'([^']*)'|"([^"]*)"|(\S+))""", options)
            if match:
                model = next(filter(None, match.groups()), '')
        except (ValueError, subprocess.TimeoutExpired):
            pass
        found[queue] = resolve(queue, listing, model)
    return found
