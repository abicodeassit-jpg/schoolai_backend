import os
import json
import unittest
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from masters import master_router

MAP = {'screen_master': {'id':'id','name':'name','route':'route','active':'active'},
       'student_master': {'id':'id','student_name':'student_name','age':'age','class_name':'class_name','scope':'school_id'},
       'employee_master': {'id':'id','employee_name':'employee_name','department':'department','designation':'designation','scope':'school_id'}}


class Cursor:
    def __init__(self, rows): self.rows = rows
    def fetchall(self): return self.rows
    def fetchone(self): return self.rows[0] if self.rows else None


class FakeConnection:
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def execute(self, query, params=()):
        if isinstance(query, str):
            return Cursor([{'table_name':t,'column_name':c} for t,m in MAP.items() for c in m.values()])
        statement = query.as_string()
        if '"screen_master"' in statement:
            return Cursor([{'name':'Students','route':'/students'}, {'name':'Employees','route':'/employees'}])
        if statement.startswith('SELECT'): return Cursor([])
        return Cursor([{'id':'test-id'}])


class MasterTests(unittest.TestCase):
    def setUp(self):
        env = {'MASTER_DATABASE_URL':'postgresql://unused', 'MASTER_SCHEMA_MAP':json.dumps(MAP),
               'MASTER_ADMIN_USERNAME':'admin', 'MASTER_SCOPE_ID':'school-1',
               'MASTER_ALLOWED_ROUTES':'/students,/employees', 'JWT_SECRET':'test-only-secret-long-enough-123456', 'DEMO_PASSWORD':'test-only-password'}
        self.env = patch.dict(os.environ, env)
        self.env.start(); self.addCleanup(self.env.stop)
        self.db = patch('psycopg.connect', return_value=FakeConnection())
        self.db.start(); self.addCleanup(self.db.stop)
        app = FastAPI()
        app.include_router(master_router(lambda: 'admin'))
        self.client = TestClient(app)

    def test_screens_and_records(self):
        self.assertEqual(len(self.client.get('/api/screens').json()), 2)
        for kind, body in [('students', {'student_name':'Test','age':12}), ('employees', {'employee_name':'Test'})]:
            self.assertEqual(self.client.get('/api/'+kind).status_code, 200)
            self.assertEqual(self.client.post('/api/'+kind, json=body).status_code, 200)
            self.assertEqual(self.client.put('/api/'+kind+'/test-id', json=body).status_code, 200)
            self.assertEqual(self.client.post('/api/'+kind, json={}).status_code, 422)

    def test_disabled_access(self):
        with patch.dict(os.environ, {'MASTER_ADMIN_USERNAME':''}):
            self.assertEqual(self.client.get('/api/students').status_code, 403)


if __name__ == '__main__': unittest.main()
