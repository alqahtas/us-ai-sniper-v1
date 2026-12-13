import os
import tempfile
import unittest
from unittest.mock import patch
import bonawal_app as app
from bonawal_status import TeamStatus


class ProviderShapeTests(unittest.TestCase):
    def test_flow_accepts_envelope_and_direct_list(self):
        rows=[{'strike':'7000'}]
        self.assertEqual(rows,app.normalize_flow(rows))
        self.assertEqual(rows,app.normalize_flow({'data':rows}))

    def test_flow_malformed_shapes_raise_named_error(self):
        for value in [None,'error',42,{}, {'data':None},{'data':{}},[None],[[]]]:
            with self.subTest(value=value), self.assertRaises(app.FlowResponseShapeError):app.normalize_flow(value)

    def test_empty_flow_fails_before_model_calls(self):
        with self.assertRaises(app.EmptyFlowDataError):app.normalize_flow([])

    def test_model_accepts_reasoning_and_text_messages(self):
        value={'output':[{'type':'reasoning'}, {'type':'message','content':[{'type':'output_text','text':' safe '}]}]}
        self.assertEqual('safe',app.model_answer(value))

    def test_model_malformed_shapes_raise_named_error(self):
        values=[None,[],{}, {'output':{}},{'output':[None]}, {'status':{},'output':[]}, {'output':[{'type':'message','content':None}]}, {'output':[{'type':'message','content':[None]}]}, {'output':[{'type':'message','content':[{'type':'output_text','text':None}]}]}]
        for value in values:
            with self.subTest(value=value), self.assertRaises(app.ModelResponseShapeError):app.model_answer(value)

    def test_model_empty_and_incomplete_are_not_success(self):
        with self.assertRaises(app.EmptyModelOutputError):app.model_answer({'output':[]})
        with self.assertRaises(app.IncompleteModelResponseError):app.model_answer({'status':'incomplete','output':[]})

    def test_model_shape_failure_persists_role_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            status=TeamStatus(temp+'/test.sqlite')
            def fake(url,key,payload=None):
                return [{'strike':'7000'}] if payload is None else []
            with patch.object(app,'STATUS',status),patch.dict(os.environ,{'OPENAI_API_KEY':'fake','UNUSUAL_WHALES_API_KEY':'fake'}),self.assertRaises(app.ModelResponseShapeError):
                app.meeting('test',fake)
            roles=status.snapshot()['roles']
            self.assertEqual('ModelResponseShapeError',next(x for x in roles if x['role']=='news')['error_type'])
            self.assertEqual(9,sum(x['state']=='blocked' for x in roles))


if __name__=='__main__':unittest.main(verbosity=2)
