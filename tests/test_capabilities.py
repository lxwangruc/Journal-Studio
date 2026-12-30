from pathlib import Path
import unittest

from printing.cups import discover
from printing.capabilities import resolve
from printing.validation import command


def fixture(name):
    return (Path(__file__).parent/'fixtures'/(name+'.txt')).read_text()


class Printing(unittest.TestCase):
    def job(self, cap, media, **options):
        values = {k: v['default'] for k, v in cap['settings'].items()}
        values.update(options)
        return command({'Test': cap}, dict(queue='Test', media=media, **values))

    def test_selphy(self):
        cap = resolve('Canon_SELPHY_CP1300', fixture('canon'))
        self.assertEqual(cap['default'], 'Postcard')
        self.assertEqual(len(cap['media']), 6)
        for m in cap['media']:
            args = self.job(cap, m['id'], ColorModel='AutoGray')
            self.assertIn('media='+m['id'], args)
            self.assertIn('print-scaling=none', args)
            self.assertIn('ColorModel=AutoGray', args)
            y = {100: 3.7, 89: 3.4, 54: 6.4}[m['width']]
            self.assertEqual(m['margins']['top'], 0 if m['borderless'] else y)
        for bad in ['Custom.100x148mm', 'A4', 'Postcard -n 2']:
            with self.assertRaises(ValueError):
                self.job(cap, bad)
        for bad in [{'ColorModel': 'Other'}, {'print-scaling': 'fill'}, {'copies': '2'}]:
            with self.assertRaises(ValueError):
                self.job(cap, 'Postcard', **bad)

    def test_renamed(self):
        def run(*args):
            if args[0] == 'lpstat':
                return 'device for Test: mock'
            return fixture('canon') if args[-1] == '-l' else "printer-make-and-model='Canon SELPHY CP1300'"
        self.assertEqual(discover(run)['Test']['model'], 'selphy')

    def test_epson(self):
        cap = resolve('EPSON_ET_2850_Series', fixture('epson'))
        for media in ['Custom.54x86mm', 'Custom.215.9x1200mm', 'Custom.77x105mm', 'A4']:
            self.assertIn('cupsPrintQuality=High', self.job(cap, media))
        for media in ['Custom.53x86mm', 'Custom.216x1200mm', 'Custom.54x1201mm']:
            with self.assertRaises(ValueError):
                self.job(cap, media)

    def test_generic(self):
        cap = resolve('Test', fixture('generic'))
        self.assertEqual(cap['settings'], {})
        self.assertIsNone(cap['media'][0]['margins'])
        self.assertIn('media=Custom.45x80mm', self.job(cap, 'Custom.45x80mm'))
        with self.assertRaises(ValueError):
            self.job(cap, 'A6')

    def test_no_scaling_support(self):
        cap = resolve('Test', fixture('generic')+'print-scaling: *auto fit')
        with self.assertRaises(ValueError):
            self.job(cap, 'A4')
