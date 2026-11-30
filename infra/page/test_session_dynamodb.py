"""Real DynamoDB Local conditions and atomic fencing. Run via test-session.sh."""
import os
from pathlib import Path
import sys
import threading
import unittest
import uuid

sys.path.insert(0,str(Path(__file__).parent / 'session'))
from session_store import Store, Conflict


@unittest.skipUnless(os.environ.get('SESSION_DYNAMODB_ENDPOINT'), 'Dedicated DynamoDB Local pass required')
class ConditionalSessionTest(unittest.TestCase):
    def setUp(self):
        import boto3
        self.client = boto3.client('dynamodb', endpoint_url=os.environ['SESSION_DYNAMODB_ENDPOINT'],
                                   region_name='us-east-1', aws_access_key_id='synthetic',
                                   aws_secret_access_key='synthetic')
        self.table = 'session-test-'+uuid.uuid4().hex
        self.client.create_table(TableName=self.table, BillingMode='PAY_PER_REQUEST',
            KeySchema=[{'AttributeName':'pk','KeyType':'HASH'}],
            AttributeDefinitions=[{'AttributeName':'pk','AttributeType':'S'}])
        self.addCleanup(lambda:self.client.delete_table(TableName=self.table))
        self.store = Store(self.table,self.client)

    def test_two_refresh_claimants_have_only_one_winner(self):
        self.store.commit((None,{'pk':'session:synthetic','status':'ACTIVE'}))
        old = self.store.get('session:synthetic')
        barrier = threading.Barrier(2)
        results = []
        def claim(nonce):
            barrier.wait()
            try:
                self.store.commit((old,dict(old,claim=nonce)))
                results.append('acquired')
            except Conflict:
                results.append('fenced')
        threads = [threading.Thread(target=claim,args=(nonce,)) for nonce in ('one','two')]
        for thread in threads: thread.start()
        for thread in threads: thread.join(timeout=10)
        self.assertCountEqual(['acquired','fenced'],results)
        self.assertIn(self.store.get(old['pk'])['claim'],('one','two'))

    def test_cancelled_callback_cannot_create_session_atomically(self):
        self.store.commit((None,{'pk':'flow:synthetic','status':'EXCHANGING'}))
        old = self.store.get('flow:synthetic')
        self.store.commit((old,dict(old,status='REVOKED')))
        with self.assertRaises(Conflict):
            self.store.commit((old,dict(old,status='COMPLETED')),
                              (None,{'pk':'session:synthetic','status':'ACTIVE'}))
        self.assertIsNone(self.store.get('session:synthetic'))
        self.assertEqual('REVOKED',self.store.get('flow:synthetic')['status'])

    def test_revoked_refresh_completion_cannot_restore_tokens(self):
        self.store.commit((None,{'pk':'session:synthetic','status':'ACTIVE','refresh':'synthetic'}))
        old = self.store.get('session:synthetic')
        self.store.commit((old,{'pk':old['pk'],'status':'REVOKED'}))
        with self.assertRaises(Conflict):
            self.store.commit((old,dict(old,refresh='rotated')))
        item = self.store.get(old['pk'])
        self.assertEqual('REVOKED',item['status'])
        self.assertNotIn('refresh',item)
