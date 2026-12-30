"""Resolve advertised choices against the supported driver vocabulary."""
from .profiles import MODELS, identify


def resolve(queue, listing, make_model=''):
    choices, defaults = {}, {}
    for line in listing.splitlines():
        label, sep, values = line.partition(':')
        if not sep:
            continue
        key = label.split('/')[0].strip()
        choices[key] = [v.lstrip('*') for v in values.split()]
        for value in values.split():
            if value.startswith('*'):
                defaults[key] = value[1:]

    model = identify(queue, make_model)
    policy = MODELS[model]
    pages = choices.get('PageSize', [])
    media = []
    for size, (width, height) in policy['sizes'].items():
        for borderless in (False, True):
            expected = size + ('.Borderless' if borderless else '')
            native = next((v for v in pages if v.lower() == expected.lower()), None)
            if not native:
                continue
            margins = None
            if size in policy['margins']:
                insets = (0, 0, 0, 0) if borderless else policy['margins'][size]
                margins = dict(zip(('left', 'right', 'top', 'bottom'), insets))
            media.append(dict(id=native, width=width, height=height, borderless=borderless,
                              margins=margins, source='model' if margins else 'unknown'))
    settings = {}
    for key, allowed in policy['settings'].items():
        values = [v for v in allowed if v in choices.get(key, [])]
        if values:
            default = policy.get('preferred', {}).get(key, defaults.get(key))
            settings[key] = dict(values=values, default=default if default in values else values[0])
    custom = policy['limits'] if any(v.startswith('Custom.') for v in pages) else None
    return dict(model=model, fixedMedia=policy['limits'] is None, media=media, default=defaults.get('PageSize'), custom=custom,
                settings=settings, actualSize='none' in choices.get('print-scaling', ['none']))
