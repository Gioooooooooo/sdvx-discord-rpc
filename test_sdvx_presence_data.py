"""Run with: .venv\\Scripts\\python.exe -m unittest -v test_sdvx_presence_data"""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from sdvx_presence_data import FeedState, LocalScores, clean, difficulty, numeric_score


class TestPresence(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(clean('  A &amp; B  '), 'A & B')
        self.assertEqual(difficulty(2), 'EXH')
        self.assertEqual(difficulty('MXM'), 'MXM')
        self.assertEqual(numeric_score('9,876,543'), 9876543)
        self.assertIsNone(numeric_score('unknown'))
        self.assertIsNone(numeric_score('10,000,001'))

    def test_hover_shows_personal_best(self):
        state = FeedState()
        self.assertTrue(state.ingest({'type': 'cursong', 'data': {
            'title': 'Sample Song', 'cdiff': 'EXH', 'lv': 16,
            'best_score': 9876543, 'best_lamp': 5}}))
        self.assertEqual(state.activity(100)['details'], 'Sample Song')
        self.assertIn('Selecting EXH Lv.16', state.activity(100)['state'])
        self.assertIn('PB 9,876,543', state.activity(100)['state'])
        self.assertIn('UC', state.activity(100)['state'])

    def test_play_inherits_selected_pb(self):
        state = FeedState()
        state.ingest({'type':'history_cursong','data':{'title':'A','difficulty':'MXM','lv':18,'best_score':9000000}})
        state.ingest({'type':'nowplaying','data':{'title':'A','difficulty':'MXM','level':18}})
        self.assertIn('Playing MXM Lv.18', state.activity(100)['state'])
        self.assertIn('PB 9,000,000', state.activity(100)['state'])

    def test_live_score_only_when_provided(self):
        state = FeedState()
        state.ingest({'type':'nowplaying','data':{'title':'A','difficulty':'NOV','level':3}})
        self.assertNotIn('Score', state.activity(100)['state'])
        state.ingest({'type':'nowplaying','data':{'title':'A','difficulty':'NOV','level':3,'score':5432100}})
        self.assertIn('Score 5,432,100', state.activity(100)['state'])

    def test_results_never_claim_stale_result(self):
        state = FeedState()
        result = {'type':'today_results','data':{'items':[{'title':'A','difficulty':'EXH','score':9000000,'date':'2026-11-12'}]}}
        self.assertTrue(state.ingest(result))
        self.assertEqual(state.mode, 'idle')
        state.ingest({'type':'nowplaying','data':{'title':'B','difficulty':'EXH'}})
        self.assertFalse(state.ingest(result))
        self.assertEqual(state.mode, 'play')
        newer = {'type':'today_results','data':{'items':[{'title':'B','difficulty':'EXH','score':9600000,'date':'2026-11-12'}]}}
        self.assertTrue(state.ingest(newer))
        self.assertEqual(state.mode, 'result')
        self.assertIn('Score 9,600,000', state.activity(100)['state'])

    def test_session_count_and_reset(self):
        state = FeedState()
        state.ingest({'type':'session_stats','data':{'plays':12}})
        self.assertIn('12 plays', state.activity(100)['state'])
        state.reset()
        self.assertEqual(state.activity(100)['state'], 'In game')

    def test_helper_controls_ignored(self):
        state = FeedState()
        self.assertFalse(state.ingest({'type':'hello','data':{}}))
        self.assertFalse(state.ingest({'type':'nowplaying','data':{'level':17}}))

    def test_sqlite_local_best_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'helper.db'
            with closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE personal_results(title TEXT,difficulty INT,score INT,bestscore INT)')
                db.execute('INSERT INTO personal_results VALUES(?,?,?,?)',('A',2,9623456,0))
                db.commit()
            scores = LocalScores(path)
            state = FeedState()
            state.ingest({'type':'cursong','data':{'title':'A','difficulty':'EXH'}})
            self.assertIn('PB 9,623,456', state.activity(100, scores, 100)['state'])


if __name__ == '__main__':
    unittest.main()
