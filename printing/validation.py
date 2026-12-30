"""Only generate arguments for previously discovered queues and supported options."""
import re


def command(queues, args):
    queue, media = args['queue'], args['media']
    cap = queues[queue]
    if not cap['actualSize']:
        raise ValueError('Actual-size printing unavailable')
    if not any(m['id'] == media for m in cap['media']):
        match = re.fullmatch(r'Custom\.(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)mm', media)
        if not match or not cap['custom']:
            raise ValueError('Unsupported paper')
        width, height = map(float, match.groups())
        lo, hi, short, long = cap['custom']
        if not (lo <= width <= hi and short <= height <= long):
            raise ValueError('Outside printer limits')
    settings = cap['settings']
    if set(args) != {'queue', 'media', *settings}:
        raise ValueError('Unknown setting')
    cmd = ['lp', '-d', queue, '-t', 'Journal Studio', '-n', '1', '-o', 'media='+media,
           '-o', 'print-scaling=none', '-o', 'sides=one-sided']
    for key, setting in settings.items():
        if args[key] not in setting['values']:
            raise ValueError('Unknown setting')
        cmd.extend(['-o', key+'='+args[key]])
    return cmd + ['-']
