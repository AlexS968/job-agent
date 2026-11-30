"""Authoritative, optimistic session transitions; TTL is cleanup, never authorization."""
import copy

import boto3
from boto3.dynamodb.types import TypeSerializer
from botocore.config import Config
from botocore.exceptions import ClientError


class Conflict(Exception):
    pass


class Store:
    def __init__(self, table, client=None):
        self.table = table
        self.client = client or boto3.client('dynamodb', config=Config(
            connect_timeout=1, read_timeout=2, retries={'total_max_attempts': 1}))
        self.serializer = TypeSerializer()

    def get(self, key):
        from boto3.dynamodb.types import TypeDeserializer
        item = self.client.get_item(TableName=self.table, Key={'pk': {'S': key}},
                                    ConsistentRead=True).get('Item')
        return {k: TypeDeserializer().deserialize(v) for k, v in item.items()} if item else None

    def commit(self, *changes):
        """Each pair is (previous authoritative item or None, complete next item)."""
        operations = []
        for old, value in changes:
            item = copy.deepcopy(value)
            item['version'] = int(old['version']) + 1 if old else 1
            put = {'TableName': self.table,
                   'Item': {k: self.serializer.serialize(v) for k, v in item.items()},
                   'ConditionExpression': '#v = :v' if old else 'attribute_not_exists(pk)'}
            if old:
                put.update(ExpressionAttributeNames={'#v': 'version'},
                           ExpressionAttributeValues={':v': self.serializer.serialize(old['version'])})
            operations.append({'Put': put})
        try:
            self.client.transact_write_items(TransactItems=operations)
        except ClientError as error:
            if error.response.get('Error', {}).get('Code') == 'TransactionCanceledException':
                raise Conflict() from None
            raise
