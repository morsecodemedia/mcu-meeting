import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from processing.speaker_attribution_identity import attribution_identity, attribution_fingerprint
from processing.speaker_attribution_publisher import publish_attribution

SID='05fda6fe-706c-4e3a-a021-5dccb97bf8f5'

class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.identity=attribution_identity(SID,'a'*64,'b'*64,'c'*64,'d'*64,['SPEAKER_01'],[])
        self.payload={'schema_version':1,'thresholds':self.identity['thresholds'],
                      'reviewed_clusters':['SPEAKER_01'],'mixed_clusters':[], 'attributions':[]}
    @unittest.skipUnless(sys.platform=='darwin','macOS no-replace publication')
    def test_publish_and_no_replace(self):
        result=publish_attribution(self.root,self.identity,self.payload)
        self.assertTrue(Path(result['path']).is_dir())
        with self.assertRaises(FileExistsError): publish_attribution(self.root,self.identity,self.payload)
    @unittest.skipUnless(sys.platform=='darwin','macOS no-replace publication')
    def test_failed_write_cleans_staging(self):
        with patch('processing.speaker_attribution_publisher._write',side_effect=OSError('fail')):
            with self.assertRaises(OSError): publish_attribution(self.root,self.identity,self.payload)
        self.assertEqual(list((self.root/'processing/speaker_attribution').iterdir()),[])
    def test_invalid_review_binding(self):
        self.payload['reviewed_clusters']=[]
        with self.assertRaises(ValueError): publish_attribution(self.root,self.identity,self.payload)
    def test_symlink_parent_rejected(self):
        (self.root/'processing').symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError): publish_attribution(self.root,self.identity,self.payload)
