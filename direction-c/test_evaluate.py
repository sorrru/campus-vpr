import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from evaluate import B, CAMPUS, FIELDS, evaluate, read, save


class TestRanking(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.path = self.out/'test.csv'
        self.rows = read(B/CAMPUS/'candidates.csv')

    def score(self):
        save(self.path,FIELDS,[[r[k] for k in FIELDS.split(',')] for r in reversed(self.rows)])
        return evaluate(CAMPUS,self.path,self.out)

    def test_sample(self):
        self.assertEqual([r[3:] for r in self.score()],[[60,1,1,1]]*2)
        sample = next(r for r in read(self.out/'to_A.csv') if r['query_id']=='P06_C_front')
        self.assertEqual(sample['first_hit_rank'],'1')

    def test_missing(self):
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.score()

    def test_duplicate(self):
        self.rows.append(self.rows[0])
        with self.assertRaises(ValueError):
            self.score()

    def test_sixth(self):
        first = self.rows[:10]
        target = first[0]['place_id']
        other = [r for r in first if r['place_id']!=target]
        same = [r for r in first if r['place_id']==target]
        for k,r in enumerate(other[:5]+same+other[5:],1):
            r['rank'] = str(k)
        scores = self.score()
        self.assertEqual(scores[0][3:],[60,59/60,59/60,1])
        self.assertEqual(next(r for r in read(self.out/'to_A.csv') if r['query_id']==first[0]['query_id'])['first_hit_rank'],'')

    def test_public(self):
        for split in ['view','night','both']:
            group = 'gardens-point/'+split
            expected = next(r for r in read(B/'gardens-point/summary.csv')
                            if r['experiment']==split and r['tolerance']=='0' and r['queries']=='200')
            actual = evaluate(group,B/group/'candidates.csv',self.out)[0]
            self.assertEqual(actual[4:],[float(expected[f'recall_at_{k}']) for k in [1,5,10]])
