import unittest
from evaluate import Campus, HERE, read, summarize
from fusion import decide


class FusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = Campus()
        cls.rows = list(cls.db.predictions())

    def test_tie(self):
        d = decide(reversed(self.db.groups['P06_C_front']))
        self.assertEqual(d['counts'], {'P06': 2, 'P14': 2, 'P18': 1})
        self.assertEqual(d['vote'], 'P06')

    def test_top1_outside_tie(self):
        d = decide(self.db.groups['P06_B_left'])
        self.assertEqual((d['top1'], d['tied'], d['vote']), ('P06', ['P10', 'P08'], 'P10'))

    def test_multiple_views(self):
        d = decide(self.db.groups['P05_B_front'])
        self.assertEqual((d['top1'], d['vote']), ('P05', 'P15'))
        self.assertEqual(d['counts'], {'P05': 2, 'P15': 3})

    def test_totals(self):
        total = list(summarize(self.rows))[-1]
        self.assertEqual((total['queries'], total['top1_hits'], total['vote_hits']), (120, 120, 113))
        self.assertEqual((total['corrected'], total['introduced']), (0, 7))

    def test_saved_rows(self):
        for name, rows in [('summary', list(summarize(self.rows))), ('predictions', self.rows),
                           ('cases', [r for r in self.rows if r['changed']])]:
            self.assertEqual(read(HERE / 'results' / (name + '.csv')),
                             [{k: str(v) for k, v in r.items()} for r in rows])


if __name__ == '__main__':
    unittest.main()
