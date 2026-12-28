import json
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

from PIL import Image

import app as demo_app
from evaluate import (
    HERE, Campus, read, summarize, summarize_dual_models,
)
from fusion import TAU, assess_confidence, decide


class FusionAndDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = Campus()
        cls.dino_rows = list(cls.db.predictions('dinov2-small'))
        cls.resnet_rows = list(cls.db.predictions('resnet50-v2'))
        cls.all_rows = cls.dino_rows + cls.resnet_rows

    def test_tie(self):
        d = decide(reversed(self.db.groups['P06_C_front']))
        self.assertEqual(d['counts'], {'P06': 2, 'P14': 2, 'P18': 1})
        self.assertEqual(d['vote'], 'P06')
        self.assertEqual(d['weighted'], 'P06')

    def test_top1_outside_tie_rescued_by_weighted(self):
        d = decide(self.db.groups['P06_B_left'])
        self.assertEqual((d['top1'], d['tied'], d['vote']), ('P06', ['P10', 'P08'], 'P10'))
        self.assertEqual(d['weighted'], 'P06')

    def test_multiple_views_rescued_by_weighted_and_adaptive(self):
        opt = self.db.opt_predictions['dinov2-small', 'full', 'P05_B_front']
        d = decide(self.db.groups['P05_B_front'], tau=TAU, threshold=opt['threshold'])
        self.assertEqual((d['top1'], d['vote'], d['weighted'], d['adaptive']),
                         ('P05', 'P15', 'P05', 'P05'))
        self.assertEqual(d['counts'], {'P05': 2, 'P15': 3})
        self.assertFalse(d['adaptive_triggered'])
        self.assertGreater(d['weights']['P05'], d['weights']['P15'])

    def test_resnet50_error_correction_and_cascade_complementarity(self):
        p17 = self.db.case_detail('P17_C_front', model='resnet50-v2', condition='full')
        self.assertEqual((p17['truth'], p17['top1'], p17['vote'],
                          p17['weighted'], p17['rerank'], p17['cascade']),
                         ('P17', 'P20', 'P20', 'P17', 'P17', 'P17'))

        # P15_C_front: standalone E6 falls back to wrong Top-1 (P11), while Cascade falls back to E2 (P15)!
        p15 = self.db.case_detail('P15_C_front', model='resnet50-v2', condition='full')
        self.assertEqual((p15['truth'], p15['top1'], p15['rerank'], p15['cascade']),
                         ('P15', 'P11', 'P11', 'P15'))
        self.assertEqual(p15['cascade_stage'], 'weighted_fallback')

    def test_confidence_tiers(self):
        high = assess_confidence(0.91, gap=0.22, threshold=0.16, weight_shares={'P05': 0.97, 'P15': 0.03})
        self.assertEqual(high['level'], 'high')

        verified = assess_confidence(
            0.78, gap=0.05, threshold=0.16, weight_shares={'P06': 0.62, 'P14': 0.38},
            rerank_detail={'triggered': True, 'fallback_reason': '', 'candidates': [{'inliers': 24}]},
        )
        self.assertEqual(verified['level'], 'verified')

        low_sim = assess_confidence(0.31, gap=0.02, threshold=0.16, weight_shares={'P01': 0.4, 'P02': 0.6})
        self.assertEqual(low_sim['level'], 'low')

        low_ambig = assess_confidence(
            0.62, gap=0.01, threshold=0.16,
            weight_shares={'P01': 0.35, 'P02': 0.34, 'P03': 0.31},
            rerank_detail={'triggered': True, 'fallback_reason': 'no_local_support'},
        )
        self.assertEqual(low_ambig['level'], 'low')

    def test_totals_dual_models(self):
        dino_total = list(summarize(self.dino_rows))[-1]
        self.assertEqual(
            (dino_total['queries'], dino_total['top1_hits'], dino_total['vote_hits'],
             dino_total['weighted_hits'], dino_total['adaptive_hits'],
             dino_total['rerank_hits'], dino_total['cascade_hits']),
            (120, 120, 113, 120, 120, 120, 120),
        )
        self.assertEqual((dino_total['corrected'], dino_total['introduced']), (0, 7))
        self.assertEqual((dino_total['cascade_corrected'], dino_total['cascade_introduced']), (0, 0))
        self.assertEqual(dino_total['triggered_calls'], 29)

        res_total = list(summarize(self.resnet_rows))[-1]
        self.assertEqual(
            (res_total['queries'], res_total['top1_hits'], res_total['vote_hits'],
             res_total['weighted_hits'], res_total['adaptive_hits'],
             res_total['rerank_hits'], res_total['cascade_hits']),
            (120, 110, 108, 111, 111, 116, 117),
        )
        self.assertEqual((res_total['weighted_corrected'], res_total['weighted_introduced']), (3, 2))
        self.assertEqual((res_total['rerank_corrected'], res_total['rerank_introduced']), (6, 0))
        self.assertEqual((res_total['cascade_corrected'], res_total['cascade_introduced']), (7, 0))
        self.assertEqual(res_total['triggered_calls'], 25)

    def test_cross_view_replay_and_short_candidate_guard(self):
        corrected = self.db.case_detail('P17_B_left', model='dinov2-small', condition='cross')
        self.assertEqual((corrected['truth'], corrected['top1'], corrected['rerank'], corrected['cascade']),
                         ('P17', 'P20', 'P17', 'P17'))
        self.assertTrue(corrected['rerank_detail']['triggered'])

        short_cases = [
            self.db.case_detail(q, model='dinov2-small', condition='cross')
            for q in self.db.queries
            if len(self.db.candidates_for(q, model='dinov2-small', condition='cross')) < 5
        ]
        self.assertTrue(len(short_cases) > 0)
        for c in short_cases:
            self.assertFalse(c['voting_available'])
            self.assertIsNone(c['vote'])
            self.assertIsNone(c['weighted'])
            self.assertIn(c['rerank'], self.db.places)

    def test_saved_rows_and_figures(self):
        dual_cases = [
            r for r in self.all_rows
            if (r['changed'] or r['weighted_changed'] or r['adaptive_changed']
                or r['rerank_changed'] or r['cascade_changed'] or not r['top1_correct'])
        ]
        expected_files = [
            ('summary', list(summarize(self.dino_rows))),
            ('predictions', self.dino_rows),
            ('cases', [r for r in self.dino_rows if r['changed']]),
            ('fusion_summary', list(summarize_dual_models(self.all_rows))),
            ('fusion_predictions', self.all_rows),
            ('fusion_cases', dual_cases),
            ('risk_coverage', self.db.risk_coverage_rows()),
            ('spatial_confusion', self.db.spatial_confusion_rows(self.all_rows)),
        ]
        for name, rows in expected_files:
            self.assertEqual(
                read(HERE / 'results' / (name + '.csv')),
                [{k: str(v) for k, v in r.items()} for r in rows],
            )
        for fig_name in ('fusion_comparison.png', 'risk_coverage.png', 'spatial_and_case.png'):
            fig_path = HERE / 'figures' / fig_name
            self.assertTrue(fig_path.is_file())
            with Image.open(fig_path) as im:
                self.assertEqual(im.size, (3200, 1800))

    def test_four_boundary_conditions_and_http_api(self):
        blank = Image.new('RGB', (320, 240), (200, 200, 200))
        sample_rows = [dict(r) for r in self.db.groups['P06_C_front']]

        demo_app.ensure_b_paths()
        if not demo_app.has_opencv():
            fallback = demo_app.run_live_rerank(blank, sample_rows, threshold=0.1630)
            self.assertEqual(fallback['final_place'], sample_rows[0]['place_id'])
            self.assertEqual(fallback['fallback_reason'], 'opencv_unavailable')

        for reason in ('too_few_matches', 'invalid_geometry', 'weak_geometry'):
            fake_cand = [
                dict(r, old_rank=i, new_rank=i, matches=0 if reason == 'too_few_matches' else 12,
                     inliers=0, inlier_ratio=0.0, local_score=0.0,
                     final_score=(float(r['similarity']) + 1) / 2, reason=reason)
                for i, r in enumerate(sample_rows[:3], 1)
            ]
            fake_return = {
                'query_id': 'P06_C_front',
                'model': 'dinov2-small',
                'baseline_place': sample_rows[0]['place_id'],
                'final_place': sample_rows[0]['place_id'],
                'gap': 0.1409,
                'threshold': 0.1630,
                'triggered': True,
                'fallback_reason': 'no_local_support',
                'candidates': fake_cand,
                'local_ms': 4.2,
            }
            with patch('rerank.rerank', return_value=fake_return):
                res = demo_app.run_live_rerank(blank, sample_rows, threshold=0.1630)
                self.assertEqual(res['final_place'], sample_rows[0]['place_id'])
                self.assertEqual(res['fallback_reason'], 'no_local_support')

        with demo_app.build_server('127.0.0.1', 0) as server:
            port = server.server_port
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{port}'
            try:
                for path in ('/', '/style.css', '/app.js', '/analysis.js', '/api/catalog'):
                    with urllib.request.urlopen(base + path, timeout=5) as resp:
                        self.assertEqual(resp.status, 200)

                with urllib.request.urlopen(
                    base + '/api/case?id=P06_C_right&model=dinov2-small&condition=cross', timeout=5
                ) as resp:
                    payload = json.loads(resp.read().decode('utf-8'))
                    self.assertTrue(payload['rerank_detail']['triggered'])
                    self.assertEqual(payload['opt_figure'], '/opt-figure?id=P06_C_right')
                    self.assertIn('confidence', payload)

                with urllib.request.urlopen(base + '/opt-figure?id=P17_B_left', timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertEqual(resp.headers.get_content_type(), 'image/png')

                with patch.object(demo_app, 'MODEL', HERE / 'fusion.py'), \
                     patch.object(demo_app, 'engine', return_value=object()):
                    req = urllib.request.Request(
                        base + '/api/query',
                        data=b'not-a-valid-jpeg-stream',
                        headers={'X-Campus-Upload': '1', 'Content-Type': 'image/jpeg'},
                        method='POST',
                    )
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(req, timeout=5)
                    self.assertEqual(ctx.exception.code, 400)
                    err_body = json.loads(ctx.exception.read().decode('utf-8'))
                    self.assertIn('图片无效', err_body['error'])
            finally:
                server.shutdown()


if __name__ == '__main__':
    unittest.main()
