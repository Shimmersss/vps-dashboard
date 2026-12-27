"""Exercise local deployment exports against an isolated filesystem, without SSH."""
import importlib.util
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1]


class DeployExportsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.exports = self.root / 'exports'
        spec = importlib.util.spec_from_file_location('deploy_dashboard', SCRIPTS / 'deploy-dashboard.py')
        self.deploy = importlib.util.module_from_spec(spec)
        with patch.object(sys, 'path', [str(SCRIPTS), *sys.path]):
            import siteprofile
            with patch.object(siteprofile, 'PROFILE', SCRIPTS.parent / 'dashboard/deploy/site.example.json'):
                spec.loader.exec_module(self.deploy)
        self.deploy.ROOT = self.root
        self.deploy.CHECK_ONLY = False

    def test_preflight_leaves_no_files_on_first_run(self):
        self.deploy.CHECK_ONLY = True
        self.assertTrue(self.deploy.access_secrets()['api_secret'])
        self.assertFalse(self.exports.exists())

    def test_private_exports_and_reuse_after_url_change(self):
        original = self.deploy.access_secrets()
        self.assertEqual(stat.S_IMODE(self.exports.stat().st_mode), 0o700)
        files = {p.name: p.read_bytes() for p in self.exports.iterdir()}
        self.assertEqual(set(files), {'dashboard-access.json', 'dashboard-login.txt', 'esa-origin-guard.txt'})
        self.deploy.profile['panel_url'] = 'https://new.example.org/monitor/'
        self.deploy.CHECK_ONLY = True
        self.assertEqual(self.deploy.access_secrets()['api_secret'], original['api_secret'])
        self.assertEqual(files, {p.name: p.read_bytes() for p in self.exports.iterdir()})
        self.deploy.CHECK_ONLY = False
        updated = self.deploy.access_secrets()
        self.assertEqual(updated, dict(original, url=self.deploy.profile['panel_url']))
        self.assertEqual(json.loads((self.exports / 'dashboard-access.json').read_text()), updated)
        self.assertIn(updated['url'], (self.exports / 'dashboard-login.txt').read_text())
        for path in self.exports.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
