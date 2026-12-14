import os
import tempfile
import unittest
from unittest.mock import patch
import bonawal_app as app
from bonawal_status import TeamStatus


class ProviderShapeTests(unittest.TestCase):
    def test_output_budget_defaults_and_bounds(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(1500,app.model_output_budget())
        for value in ['512','4096']:
            with patch.dict(os.environ, {'BONAWAL_MAX_OUTPUT_TOKENS':value}):
                self.assertEqual(int(value),app.model_output_budget())
        for value in ['511','4097','0','-1','bad','1.5','']:
            with self.subTest(value=value),patch.dict(os.environ, {'BONAWAL_MAX_OUTPUT_TOKENS':value}),self.assertRaises(app.ModelBudgetConfigurationError):
                app.model_output_budget()

    def test_output_budget_is_in_actual_model_payload(self):
        with tempfile.TemporaryDirectory() as temp:
            status=TeamStatus(temp+'/test.sqlite')
            payloads=[]
            def fake(url,key,payload=None):
                if payload is None:return [{'strike':'7000'}]
                payloads.append(payload)
                return {'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':'دليل محدود'}]}]}
            with patch.object(app,'STATUS',status),patch.dict(os.environ,{'OPENAI_API_KEY':'fake','UNUSUAL_WHALES_API_KEY':'fake','BONAWAL_MAX_OUTPUT_TOKENS':'1600'}):
                self.assertEqual(10,len(app.meeting('test',fake)))
            self.assertEqual(10,len(payloads))
            self.assertTrue(all(x['max_output_tokens']==1600 for x in payloads))
            self.assertTrue(all('at most 100 words' in x['instructions'] for x in payloads))

    def test_invalid_budget_fails_before_paid_provider_calls(self):
        from unittest.mock import Mock
        fetch=Mock()
        with patch.dict(os.environ,{'BONAWAL_MAX_OUTPUT_TOKENS':'9000'}),self.assertRaises(app.ModelBudgetConfigurationError):
            app.meeting('test',fetch)
        fetch.assert_not_called()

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

