import json
import os
import tempfile
import unittest
import threading
import urllib.request
import urllib.error
from unittest.mock import patch
from bonawal_status import TeamStatus
import bonawal_app as app


class StatusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = [1000.0]
        self.status = TeamStatus(self.tmp.name+'/status.sqlite', lambda: self.clock[0])
        self.old = app.STATUS
        app.STATUS = self.status

    def tearDown(self):
        app.STATUS = self.old
        self.tmp.cleanup()

    def fake(self, url, key, payload=None):
        if payload is None:
            return {'data':[{'strike':'7000','call_premium':'1','put_premium':'1'}]}
        return {'output':[{'type':'message','content':[{'type':'output_text','text':'Evidence only'}]}]}

    def test_success_all_roles_persist_and_restart_read(self):
        with patch.dict(os.environ, {'UNUSUAL_WHALES_API_KEY':'fake','OPENAI_API_KEY':'fake'}):
            result=app.meeting('test',self.fake)
        self.assertEqual(10,len(result))
        rows=TeamStatus(self.status.path).snapshot()['roles']
        self.assertEqual(11,len(rows))
        self.assertEqual({'completed'},{x['state'] for x in rows})

    def test_model_failure_records_failure_and_blocks_remaining(self):
        def fail(url,key,payload=None):
            if payload is None: return self.fake(url,key,payload)
            raise TimeoutError('SECRET')
        with patch.dict(os.environ, {'UNUSUAL_WHALES_API_KEY':'fake','OPENAI_API_KEY':'fake'}), self.assertRaises(TimeoutError):
            app.meeting('test',fail)
        rows=self.status.snapshot()['roles']
        self.assertEqual(9,sum(x['state']=='blocked' for x in rows))
        self.assertEqual('failed',next(x for x in rows if x['role']=='news')['state'])
        self.assertNotIn('SECRET',json.dumps(rows))

    def test_source_failure_blocks_all_roles(self):
        def fail(*args,**kwargs): raise ConnectionError('private detail')
        with patch.dict(os.environ, {'UNUSUAL_WHALES_API_KEY':'fake'}), self.assertRaises(ConnectionError):
            app.meeting('test',fail)
        rows=self.status.snapshot()['roles']
        self.assertEqual(10,sum(x['state']=='blocked' for x in rows))

    def test_stalled_runner_not_reported_running(self):
        self.status.begin(['news'])
        self.status.started('news')
        self.clock[0]+=901
        self.assertEqual('stalled',self.status.snapshot()['roles'][0]['state'])

    def test_empty_output_is_failure(self):
        def empty(url,key,payload=None): return self.fake(url,key) if payload is None else {'output':[]}
        with patch.dict(os.environ, {'UNUSUAL_WHALES_API_KEY':'fake','OPENAI_API_KEY':'fake'}), self.assertRaises(ValueError):
            app.meeting('test',empty)
        self.assertEqual('failed',next(x for x in self.status.snapshot()['roles'] if x['role']=='news')['state'])

    def test_error_message_is_not_stored(self):
        self.status.failed('news','token=secret')
        self.assertEqual('WorkerError',self.status.snapshot()['roles'][0]['error_type'])

    def test_status_endpoint_enforces_auth_and_serves_persisted_status(self):
        self.status.begin(['news'])
        self.status.completed('news')
        server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        url='http://127.0.0.1:'+str(server.server_port)+'/team/status'
        try:
            with patch.dict(os.environ, {'BONAWAL_ACCESS_TOKEN':'a'*32}):
                with self.assertRaises(urllib.error.HTTPError) as err:
                    urllib.request.urlopen(url)
                self.assertEqual(401,err.exception.code)
                request=urllib.request.Request(url,headers={'Authorization':'Bearer '+'a'*32})
                with urllib.request.urlopen(request) as res:
                    body=json.load(res)
                self.assertFalse(body['execution_enabled'])
                self.assertEqual('completed',body['roles'][0]['state'])
                self.assertFalse(body['scheduler_enabled'])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__=='__main__': unittest.main(verbosity=2)
