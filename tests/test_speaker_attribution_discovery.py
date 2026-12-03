import json
import sys
import tempfile
import unittest
from pathlib import Path
from processing.speaker_attribution_identity import attribution_identity
from processing.speaker_attribution_publisher import publish_attribution
from processing.speaker_attribution_discovery import discover_attributions,verify_attribution

SID='05fda6fe-706c-4e3a-a021-5dccb97bf8f5'

class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.identity=attribution_identity(SID,'a'*64,'b'*64,'c'*64,'d'*64,['SPEAKER_01'],[])
        self.payload={'schema_version':1,'thresholds':self.identity['thresholds'],
                      'reviewed_clusters':['SPEAKER_01'],'mixed_clusters':[], 'attributions':[]}
    def test_empty(self):
        self.assertEqual(discover_attributions(self.root),[])
    def test_staging_preserved(self):
        p=self.root/'processing/speaker_attribution/.attribution-staging-test'
        p.mkdir(parents=True)
        self.assertEqual(discover_attributions(self.root)[0]['classification'],'incomplete_staging')
        self.assertTrue(p.exists())
    def test_symlink_entry(self):
        base=self.root/'processing/speaker_attribution'; base.mkdir(parents=True)
        (base/('a'*64)).symlink_to(self.root,target_is_directory=True)
        self.assertEqual(discover_attributions(self.root)[0]['classification'],'unknown_entry')
    @unittest.skipUnless(sys.platform=='darwin','macOS publication')
    def test_verified_and_tampered(self):
        result=publish_attribution(self.root,self.identity,self.payload)
        self.assertEqual(discover_attributions(self.root)[0]['classification'],'verified_complete')
        target=Path(result['path'])/'attribution.json'
        target.write_text('{}')
        self.assertEqual(discover_attributions(self.root)[0]['classification'],'corrupt_publication')
        with self.assertRaises(ValueError): verify_attribution(Path(result['path']),result['fingerprint'])
    @unittest.skipUnless(sys.platform=='darwin','macOS publication')
    def test_reject_extra_file(self):
        result=publish_attribution(self.root,self.identity,self.payload)
        (Path(result['path'])/'extra').write_text('x')
        with self.assertRaises(ValueError): verify_attribution(Path(result['path']),result['fingerprint'])
