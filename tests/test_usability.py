"""Behavioral checks for progress, scenario separation and bounded background runs."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab import Harness, load
from evidence import brief_checks
import server


class UsabilityTests(unittest.TestCase):
    def test_progress_stages_are_emitted_for_real_work(self):
        updates = []
        with tempfile.TemporaryDirectory() as folder:
            report = Harness(load('cases.json')[0], out_dir=folder, progress=updates.append).run('preview')
        self.assertEqual(updates[0]['stage'], 'sources')
        self.assertEqual(updates[-1]['stage'], 'checks')
        self.assertEqual(report['status'], 'offline_preview')

    def test_observed_outcomes_are_removed_from_future_scenarios(self):
        def transport(role, messages):
            return {'action':'finish','result':{'claims':[], 'scenarios':[{'kind':'observed','label':'Already reported result'}], 'uncertainties':[]}}, {}
        with tempfile.TemporaryDirectory() as folder:
            report = Harness(load('cases.json')[0], out_dir=folder, transport=transport).run('single')
        self.assertEqual(report['scenarios'], [])
        # An observed label without accepted factual support must now be withheld.
        self.assertEqual(report['observed_outcomes'], [])
        self.assertTrue(any(x['section']=='observed_outcomes[0]' for x in report['withheld_statements']))

    def test_unclassified_legacy_scenario_is_flagged(self):
        brief = {'claims':[{'text':'fact'}], 'scenarios':[{'label':'old'}, {'label':'old2'}]}
        self.assertTrue(any('unresolved conditional' in warning for warning in brief_checks(brief, set())))

    def test_only_one_background_investigation_at_a_time(self):
        release, entered, done = threading.Event(), threading.Event(), threading.Event()
        class BlockingHarness:
            def __init__(self, request, progress):
                progress({'stage':'research','message':'Investigating evidence'})
            def run(self, mode):
                entered.set()
                release.wait(2)
                done.set()
                return {'mode':mode}
        original_thread = threading.Thread
        threads = []
        def create_thread(*args, **kwargs):
            worker = original_thread(*args, **kwargs)
            threads.append(worker)
            return worker
        with patch.object(server, 'JOBS', {}), patch.object(server, 'Harness', BlockingHarness), patch.object(server.threading, 'Thread', side_effect=create_thread):
            try:
                job_id = server.start_job({}, 'preview')
                self.assertTrue(entered.wait(1))
                self.assertEqual(server.JOBS[job_id]['stage'], 'research')
                with self.assertRaises(RuntimeError): server.start_job({}, 'preview')
            finally:
                release.set()
                self.assertTrue(done.wait(1))
                for worker in threads:
                    worker.join(1)
                    self.assertFalse(worker.is_alive())
