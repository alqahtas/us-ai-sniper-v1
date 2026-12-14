import tempfile,json,unittest
from pathlib import Path
import bonawal_app as app
class ResearchContextTests(unittest.TestCase):
 def test_missing_context_is_explicit(self):
  with tempfile.TemporaryDirectory() as t:self.assertEqual(app.research_context(Path(t)/'missing.json'),{'available':False})
 def test_invalid_or_oversize_context_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'x.json'
   for data in ['[]','{"schema_version":1,"research_only":false}',' '*32769]:
    p.write_text(data)
    with self.assertRaises(ValueError):app.research_context(p)
 def test_context_preserves_negative_evidence(self):
  d=app.research_context();self.assertTrue(d['research_only']);self.assertLess(d['findings'][0]['profit_factor'],1)
if __name__=='__main__':unittest.main()
