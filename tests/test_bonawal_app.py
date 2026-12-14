import unittest
from unittest.mock import patch
from bonawal_app import meeting, ROLES

class MeetingTests(unittest.TestCase):
    @patch.dict("os.environ", {"OPENAI_API_KEY":"fake","UNUSUAL_WHALES_API_KEY":"fake"})
    def test_roles(self):
        calls=[]
        def fetch(url,key,payload=None):
            calls.append(payload)
            if payload is None:
                return {"data":[{"strike":7200,"call_premium":"100","put_premium":"200"}]}
            return {"output":[{"type":"message","content":[{"type":"output_text","text":"test report"}]}]}
        reports=meeting("update",fetch)
        self.assertEqual(len(reports),10)
        self.assertEqual(reports[-1]["role"],"manager")
        self.assertEqual(len(calls),11)
        self.assertIn("prior_reports",calls[-1]["input"])
    @patch.dict("os.environ", {"OPENAI_API_KEY":"fake","UNUSUAL_WHALES_API_KEY":"fake"})
    def test_invalid_flow(self):
        with self.assertRaises(ValueError):
            meeting("update",lambda *args: {"data":"invalid"})

if __name__=="__main__":
    unittest.main()
