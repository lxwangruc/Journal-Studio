"""Model policies. Dimensions and insets are in portrait feed millimetres."""
import re

# Insets are ordered left, right, top, bottom.
STANDARD = {'A4': (210, 297), 'A5': (148, 210), 'A6': (105, 148),
            'Letter': (215.9, 279.4), 'Legal': (215.9, 355.6)}
GENERIC = dict(sizes=STANDARD, margins={}, limits=(1, 2000, 1, 2000), settings={})
EPSON = dict(sizes=STANDARD, limits=(54, 215.9, 86, 1200),
             margins={'A4': (3, 3, 3, 3), 'Letter': (3, 3, 3, 3)},
             preferred={'cupsPrintQuality': 'High'},
             settings={'MediaType': ('Stationery', 'PhotographicGlossy',
                                     'PhotographicMatte', 'PhotographicSemiGloss',
                                     'PhotographicHighGloss'),
                       'ColorModel': ('RGB', 'Gray'),
                       'cupsPrintQuality': ('High', 'Normal')})
SELPHY = dict(sizes={'Postcard': (100, 148), '89x119mm': (89, 119), '54x86mm': (54, 86)},
              margins={'Postcard': (2.5, 2.5, 3.7, 3.7),
                       '89x119mm': (2.5, 2.5, 3.4, 3.4),
                       '54x86mm': (2.5, 2.5, 6.4, 6.4)},
              limits=None, settings={'ColorModel': ('RGB', 'Gray', 'AutoGray'),
                                     'cupsPrintQuality': ('Normal',),
                                     'print-content-optimize': ('photo', 'auto'),
                                     'cupsRenderingIntent': ('relative', 'relative-bpc')})
MODELS = {'epson': EPSON, 'selphy': SELPHY, 'generic': GENERIC}


def identify(queue, make_model=''):
    for value in (make_model, queue):
        name = re.sub('[^a-z0-9]', '', value.lower())
        if re.search(r'selphycp1300(?![0-9])', name):
            return 'selphy'
        if re.search(r'epson(?:ecotank)?et2850(?![0-9])', name):
            return 'epson'
    return 'generic'
