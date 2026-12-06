"""Offline delivery classification, command recovery and safe timing contracts."""
import contextlib
import io
import json
import unittest
from unittest.mock import Mock, patch

import telegram_shared as shared
import telegram_worker as worker
import telegram_http as http
from test_http import Connection
from test_browsing import screen
import test_ingress


class WorkingMessageTest(unittest.TestCase):
    def payload(self, **changes):
        return dict(v=2, bot_id='123', update_id=90, kind='MENU', user_id=456,
                    private_chat_id=456, received_at=1000, message_date=1000,
                    command_message_id=77, **changes)

    def app(self, sender):
        return worker.Worker('123','/token','cluster','job_agent','secret',queue_url='queue',
            rds=Mock(),sqs=Mock(),monotonic=lambda:1000,wall=lambda:1000,
            screen_sender=sender,command_deleter=Mock(return_value=('DELIVERED',None,None,'OK')))

    def database(self, claims, completions):
        db=Mock()
        queues={'process':[{'outcome':'OK'}], 'claim':claims, 'complete':completions}
        db.call.side_effect=lambda op,p: queues[op].pop(0)
        return db

    def claim(self, message=800, number=1):
        return {'outcome':'OK','claim':f'00000000-0000-4000-8000-{number:012d}',
                'screen':screen(), 'message_id':message}

    def run_app(self, app, db, payload=None):
        with patch.object(worker,'BrowseDatabase',return_value=db):
            return app.run_browse({},payload or self.payload(),'123:synthetic_token',1050)

    def test_ingress_command_id_and_legacy_queue_payload(self):
        fixture=test_ingress.IngressTest();fixture.setUp()
        for command in ('/start','/help'):
            event=fixture.event(command)
            payload=shared.parse_update(event['body'],'123',1000)
            self.assertEqual(77,payload['command_message_id'])
            self.assertEqual(payload,shared.parse_payload(shared.validate_payload(payload),'123',1000))
            legacy=dict(payload);legacy.pop('command_message_id')
            self.assertEqual(legacy,shared.parse_payload(shared.validate_payload(legacy),'123',1000))
            for invalid in (None,True,0,-1,'77',2**63):
                changed=json.loads(event['body']);changed['message']['message_id']=invalid
                with self.assertRaises(ValueError): shared.parse_update(json.dumps(changed),'123',1000)
                with self.assertRaises(ValueError): shared.validate_payload(dict(payload,command_message_id=invalid))
        for command in ('/status','/start '+'A'*43):
            payload=shared.parse_update(fixture.event(command)['body'],'123',1000)
            self.assertEqual(1,payload['v']);self.assertNotIn('command_message_id',payload)

    def test_exact_edit_error_classification_and_bound_id(self):
        cases=[(400,'message to edit not found','UNUSABLE'),
               (400,"message can't be edited",'UNUSABLE'),
               (400,'message is not modified','DELIVERED'),
               (400,'message is not modified: specified new message content and reply markup are exactly the same as a current content and reply markup of the message','DELIVERED'),
               (400,"can't parse entities",'PERMANENT'),
               (400,'message text is empty','PERMANENT'),
               (401,'Unauthorized','PERMANENT'),(404,'Not Found','PERMANENT')]
        for status,description,outcome in cases:
            c=Connection(status,json.dumps({'ok':False,'error_code':status,
                'description':('Bad Request: '+description) if status==400 else description}).encode())
            result=http.send_screen('123:synthetic_token','123',456,{'text':'Menu'},800,
                                    1020,lambda:1000,lambda *a,**k:c)
            self.assertEqual(outcome,result[0],description)
            if outcome=='DELIVERED': self.assertEqual(800,result[1])
        c=Connection(429,b'{"ok":false,"error_code":429,"parameters":{"retry_after":2}}')
        self.assertEqual('PROVEN_NOT_DELIVERED',http.send_screen('123:synthetic_token','123',456,
            {'text':'Menu'},800,1020,lambda:1000,lambda *a,**k:c)[0])
        c=Connection(body=b'{"ok":true,"result":{"message_id":999}}')
        self.assertEqual('AMBIGUOUS',http.send_screen('123:synthetic_token','123',456,
            {'text':'Menu'},800,1020,lambda:1000,lambda *a,**k:c)[0])
        c=Connection(400,b'{"ok":false,"error_code":400,"description":"Bad Request: message is not modified"}')
        self.assertEqual('PERMANENT',http.send_screen('123:synthetic_token','123',456,
            {'text':'Menu'},None,1020,lambda:1000,lambda *a,**k:c)[0])

    def test_one_replacement_only_after_sql_authorizes_it(self):
        sender=Mock(side_effect=[('UNUSABLE',None,None,'MESSAGE_UNUSABLE'),('DELIVERED',801,None,'OK')])
        app=self.app(sender);db=self.database([self.claim(),self.claim(None,2)],
                                               [{'outcome':'PENDING'},{'outcome':'SENT'}])
        self.assertTrue(self.run_app(app,db))
        self.assertEqual([800,None],[c.args[4] for c in sender.call_args_list])
        self.assertEqual(['UNUSABLE','DELIVERED'],[c.args[1]['result'] for c in db.call.call_args_list if c.args[0]=='complete'])
        app.command_deleter.assert_called_once()
        # Uncertain completion of the unusable edit never authorizes a send.
        sender=Mock(return_value=('UNUSABLE',None,None,'MESSAGE_UNUSABLE'));app=self.app(sender)
        db=self.database([self.claim()],[TimeoutError()]*3)
        def call(op,p):
            if op=='complete': raise TimeoutError('private')
            return {'outcome':'OK'} if op=='process' else self.claim()
        db.call.side_effect=call
        self.assertFalse(self.run_app(app,db));self.assertEqual(1,sender.call_count)

    def test_uncertain_edit_replay_and_new_start_no_blind_replacement(self):
        for message in (None,800):
            sender=Mock(return_value=('AMBIGUOUS',None,None,'HTTP_UNCERTAIN'))
            app=self.app(sender);db=self.database([self.claim(message)],[{'outcome':'UNCERTAIN'}])
            self.assertTrue(self.run_app(app,db));self.assertEqual(1,sender.call_count)
            db.call.side_effect=lambda op,p: {'outcome':'REPLAY' if op=='process' else 'UNCERTAIN'}
            self.assertTrue(self.run_app(app,db));self.assertEqual(1,sender.call_count)
            app.command_deleter.assert_not_called()
        for outcome in ('PERMANENT','PROVEN_NOT_DELIVERED'):
            sender=Mock(return_value=(outcome,None,2 if outcome=='PROVEN_NOT_DELIVERED' else None,'ERROR'))
            app=self.app(sender);db=self.database([self.claim()],[{'outcome':'FAILED_PERMANENT'}])
            self.assertTrue(self.run_app(app,db));self.assertEqual(1,sender.call_count)

    def test_deletion_is_best_effort_only_after_confirmed_start(self):
        for result in (('PERMANENT',None,None,'HTTP_PERMANENT'),TimeoutError('secret')):
            app=self.app(Mock(return_value=('DELIVERED',800,None,'OK')))
            if isinstance(result,Exception):app.command_deleter.side_effect=result
            else:app.command_deleter.return_value=result
            self.assertTrue(self.run_app(app,self.database([self.claim()],[{'outcome':'SENT'}])))
            self.assertEqual(1,app.command_deleter.call_count)
        for kind in ('HELP','MENU'):
            app=self.app(Mock(return_value=('DELIVERED',800,None,'OK')))
            payload=self.payload();payload['kind']=kind;payload.pop('command_message_id')
            self.assertTrue(self.run_app(app,self.database([self.claim()],[{'outcome':'SENT'}]),payload))
            app.command_deleter.assert_not_called()
        c=Connection(body=b'{"ok":true,"result":true}')
        self.assertEqual('DELIVERED',http.delete_command('123:synthetic_token','123',456,77,
            1002,lambda:1000,lambda *a,**k:c)[0])
        self.assertEqual('/bot123:synthetic_token/deleteMessage',c.request_call[0][1])

    def test_safe_timing_and_completion_budget(self):
        log=io.StringIO();app=self.app(Mock(return_value=('DELIVERED',800,None,'OK')))
        with contextlib.redirect_stdout(log):
            self.assertTrue(self.run_app(app,self.database([self.claim()],[{'outcome':'SENT'}])))
            self.assertTrue(app.defer({'receiptHandle':'synthetic_receipt',
                'attributes':{'ApproximateReceiveCount':'2'}},payload=self.payload()))
            shared.timing('db_process',0,lambda:0.123,self.payload(),2,'private secret token')
        records=[json.loads(line) for line in log.getvalue().splitlines()]
        self.assertTrue({'db_process','db_claim','telegram_screen','db_complete','command_delete','queue_deferral'} <= {r['stage'] for r in records})
        self.assertEqual(2,next(r['attempt'] for r in records if r['stage']=='queue_deferral'))
        self.assertTrue(all(set(r)=={'event','stage','duration_ms','attempt','outcome','correlation'} for r in records))
        for private in ('synthetic_token','synthetic_receipt','456','"message_id"','private secret token'):
            self.assertNotIn(private,log.getvalue())
        self.assertEqual('OTHER',records[-1]['outcome'])
        self.assertEqual(123,records[-1]['duration_ms'])
        clock=[1000]
        app=self.app(Mock())
        app.monotonic=lambda:clock[0]
        def delayed(*_args):
            clock[0]=1042
            return ('AMBIGUOUS',None,None,'HTTP_UNCERTAIN')
        app.screen_sender.side_effect=delayed
        db=self.database([self.claim()],[{'outcome':'UNCERTAIN'}])
        self.assertFalse(self.run_app(app,db))
        self.assertEqual(1,app.screen_sender.call_count)
        self.assertNotIn('complete',[c.args[0] for c in db.call.call_args_list])
