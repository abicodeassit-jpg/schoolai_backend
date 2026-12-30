"""Master module backed by the existing ui_agent tables and bearer auth."""
import json
import logging
import os
from contextlib import contextmanager
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict, field_validator

logger = logging.getLogger(__name__)


class Student(BaseModel):
    model_config = ConfigDict(extra='forbid')
    student_name: str = Field(min_length=1, max_length=200)
    age: int | None = Field(default=None, ge=0, le=120)
    class_name: str | None = Field(default=None, max_length=200)

    @field_validator('student_name')
    @classmethod
    def name_not_blank(cls, value):
        if not value.strip():
            raise ValueError('Student name is required')
        return value.strip()


class Employee(BaseModel):
    model_config = ConfigDict(extra='forbid')
    employee_name: str = Field(min_length=1, max_length=200)
    department: str | None = Field(default=None, max_length=200)
    designation: str | None = Field(default=None, max_length=200)

    @field_validator('employee_name')
    @classmethod
    def name_not_blank(cls, value):
        if not value.strip():
            raise ValueError('Employee name is required')
        return value.strip()


def master_router(auth):
    router = APIRouter(prefix='/api')

    def authorized(user=Depends(auth)):
        admin = os.getenv('MASTER_ADMIN_USERNAME', '')
        if not admin or user != admin or len(os.getenv('JWT_SECRET', '')) < 32:
            raise HTTPException(403, 'Master access is not permitted.')
        return user

    @contextmanager
    def database():
        url = os.getenv('DATABASE_URL', '').strip()
        raw = os.getenv('MASTER_SCHEMA_MAP', '')
        if not url:
            raise HTTPException(503, 'DATABASE_URL is not configured.')
        if not raw:
            raise HTTPException(503, 'MASTER_SCHEMA_MAP is not configured.')
        try:
            import psycopg
            from psycopg import sql
            from psycopg.rows import dict_row
            mapping = json.loads(raw)
            with psycopg.connect(url, connect_timeout=5, row_factory=dict_row) as conn:
                columns = conn.execute('SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = %s AND table_name IN (%s,%s,%s)', ('ui_agent','screen_master','student_master','employee_master')).fetchall()
                available = {}
                for row in columns:
                    available.setdefault(row['table_name'], set()).add(row['column_name'])
                required = {
                    'screen_master': ('id', 'name', 'route', 'active'),
                    'student_master': ('id', 'student_name', 'age', 'class_name'),
                    'employee_master': ('id', 'employee_name', 'department', 'designation'),
                }
                for table, keys in required.items():
                    if any(not isinstance(mapping.get(table, {}).get(k), str) or mapping[table][k] not in available.get(table, set()) for k in keys):
                        raise HTTPException(503, 'Master schema mapping does not match the database.')
                yield conn, sql, mapping
        except HTTPException as error:
            logger.error('Master database configuration check failed: %s', error.detail)
            raise
        except Exception as error:
            logger.exception('Master database validation failed: %s', error)
            raise HTTPException(503, 'Master database is unavailable or its configuration is invalid.') from None

    def table(sql, name):
        return sql.Identifier('ui_agent', name)

    def screens():
        with database() as (conn, sql, mapping):
            m = mapping['screen_master']
            query = sql.SQL('SELECT {} AS name, {} AS route FROM {} WHERE {} = %s').format(sql.Identifier(m['name']), sql.Identifier(m['route']), table(sql,'screen_master'), sql.Identifier(m['active']))
            rows = conn.execute(query, (True,)).fetchall()
            configured_routes = os.getenv('MASTER_ALLOWED_ROUTES', '').strip()
            if not configured_routes:
                raise HTTPException(503, 'MASTER_ALLOWED_ROUTES is not configured.')
            allowed = {route.strip() for route in configured_routes.split(',') if route.strip()}
            return [r for r in rows if r['route'] in ('/students','/employees') and r['route'] in allowed]

    @router.get('/screens')
    def get_screens(user=Depends(authorized)):
        return screens()

    def permit(route):
        if route not in {s['route'] for s in screens()}:
            raise HTTPException(403, 'Screen access is not permitted.')

    def records(kind, body=None, record_id=None):
        route = '/students' if kind == 'student_master' else '/employees'
        permit(route)
        fields = ('student_name','age','class_name') if kind == 'student_master' else ('employee_name','department','designation')
        with database() as (conn, sql, mapping):
            m = mapping[kind]
            ident = lambda key: sql.Identifier(m[key])
            cols = sql.SQL(', ').join(sql.SQL('{} AS {}').format(ident(k), sql.Identifier(k)) for k in ('id', *fields))
            if body is None:
                return conn.execute(sql.SQL('SELECT {} FROM {} ORDER BY {}').format(cols, table(sql, kind), ident('id'))).fetchall()
            values = [getattr(body,k) for k in fields]
            if record_id is None:
                query = sql.SQL('INSERT INTO {} ({}) VALUES ({}) RETURNING {}').format(table(sql, kind), sql.SQL(', ').join(ident(k) for k in fields), sql.SQL(', ').join(sql.Placeholder() for _ in fields), cols)
            else:
                query = sql.SQL('UPDATE {} SET {} WHERE {} = %s RETURNING {}').format(table(sql, kind), sql.SQL(', ').join(sql.SQL('{} = %s').format(ident(k)) for k in fields), ident('id'), cols)
                values.append(record_id)
            row = conn.execute(query, values).fetchone()
            if not row:
                raise HTTPException(404, 'Record not found.')
            return row

    @router.get('/students')
    def list_students(user=Depends(authorized)):
        return records('student_master')

    @router.post('/students')
    def add_student(body: Student, user=Depends(authorized)):
        return records('student_master', body)

    @router.put('/students/{id}')
    def edit_student(id: str, body: Student, user=Depends(authorized)):
        return records('student_master', body, id)

    @router.get('/employees')
    def list_employees(user=Depends(authorized)):
        return records('employee_master')

    @router.post('/employees')
    def add_employee(body: Employee, user=Depends(authorized)):
        return records('employee_master', body)

    @router.put('/employees/{id}')
    def edit_employee(id: str, body: Employee, user=Depends(authorized)):
        return records('employee_master', body, id)

    return router
