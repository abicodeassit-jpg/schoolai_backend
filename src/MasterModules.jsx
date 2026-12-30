import React, { useEffect, useImperativeHandle, useRef, useState } from 'react';
import { GraduationCap, Users } from 'lucide-react';
import './master-modules.css';
import { actionRegistry } from './action-engine';

const schemas = {
  students: { title: 'Students', fields: [{ key:'student_name', label:'Student Name', required:true }, { key:'age', label:'Age', type:'number' }, { key:'class_name', label:'Class Name' }] },
  employees: { title: 'Employees', fields: [{ key:'employee_name', label:'Employee Name', required:true }, { key:'department', label:'Department' }, { key:'designation', label:'Designation' }] }
};
export const getFormSchema = kind => schemas[kind];
async function request(api, path, options = {}) {
  const token = sessionStorage.getItem('school-ai-demo-token');
  const response = await fetch(`${api}/api${path}`, { ...options, headers:{ Authorization:`Bearer ${token}`, ...(options.body ? {'Content-Type':'application/json'} : {}) } });
  if (!response.ok) throw new Error(response.status === 403 ? 'Access denied.' : response.status === 401 ? 'Please sign in again.' : response.status === 503 ? 'Master database is unavailable or not configured.' : 'Request failed. Check the form and try again.');
  return response.json();
}
export function MasterMenu({ api, mobile = false, onNavigate }) {
  const [screens, setScreens] = useState([
    { name: 'Students', route: '/students' },
    { name: 'Employees', route: '/employees' }
  ]);
  useEffect(() => { let live = true; request(api,'/screens').then(data => { if(live && Array.isArray(data)) { setScreens(data); actionRegistry.registerScreens(data); } }).catch(() => {}); return () => { live = false; }; }, [api]);
  return screens.filter(s => ['/students','/employees'].includes(s.route)).map(s => {
    const Icon = s.route === '/students' ? GraduationCap : Users;
    return <a key={s.route} href={s.route} className={location.pathname === s.route ? 'active masterNav' : 'masterNav'} onClick={onNavigate}><Icon size={19}/><span>{s.name}</span></a>;
  });
}
export function MasterScreen({ api, kind, controllerRef }) {
  const schema = getFormSchema(kind);
  const empty = () => Object.fromEntries(schema.fields.map(f => [f.key,'']));
  const [form,setForm] = useState(empty), [id,setId] = useState(null), [rows,setRows] = useState([]), [search,setSearch] = useState('');
  const formRef = useRef(form); const idRef = useRef(id); const savingRef = useRef(false);
  const [loading,setLoading] = useState(true), [saving,setSaving] = useState(false), [notice,setNotice] = useState(null);
  async function reload() { setLoading(true); try { setRows(await request(api,`/${kind}`)); } catch(e) { setNotice({error:true,text:e.message}); } finally { setLoading(false); } }
  useEffect(() => { reload(); }, [kind]);
  function reset() { const next = empty(); formRef.current = next; setForm(next); idRef.current = null; setId(null); setNotice(null); }
  function setField(key,value) { if(schema.fields.some(f => f.key === key)) { const next = {...formRef.current,[key]:value}; formRef.current = next; setForm(next); setNotice(current => current?.error ? null : current); } }
  async function submit(e) {
    e?.preventDefault(); if(savingRef.current) return;
    const currentForm = formRef.current; const currentId = idRef.current;
    const body = Object.fromEntries(schema.fields.map(f => [f.key, f.type === 'number' ? (currentForm[f.key] === '' ? null : Number(currentForm[f.key])) : (String(currentForm[f.key] ?? '').trim() || null)]));
    if(schema.fields.some(f => f.required && !body[f.key])) { setNotice({error:true,text:'Name is required.'}); return; }
    savingRef.current = true; setSaving(true); setNotice(null);
    try { await request(api,`/${kind}${currentId === null ? '' : `/${encodeURIComponent(currentId)}`}`,{method:currentId === null ? 'POST':'PUT',body:JSON.stringify(body)}); setNotice({text:'Record saved.'}); reset(); await reload(); }
    catch(e) { setNotice({error:true,text:e.message}); } finally { savingRef.current = false; setSaving(false); }
  }
  const controller = { getFormSchema: () => schema, fillForm: values => Object.entries(values).forEach(([key, value]) => setField(key, String(value ?? ''))), resetForm: reset, submitForm: submit, searchRecords: setSearch };
  useImperativeHandle(controllerRef, () => controller);
  useEffect(() => { actionRegistry.registerScreens([{ name: schema.title, route: `/${kind}` }]); return actionRegistry.registerForm(`/${kind}`, controller); }, [kind]);
  const filtered = rows.filter(r => Object.values(r).some(v => String(v ?? '').toLowerCase().includes(search.toLowerCase())));
  return <section className="masterScreen" data-master={kind}>
    <header><div><p className="eyebrow">MASTER DATA</p><h1>{schema.title}</h1><p className="muted">Manage {kind} records</p></div></header>
    {notice && <p role="status" className={notice.error ? 'masterNotice error' : 'masterNotice'}>{notice.text}</p>}
    <form className="masterForm" onSubmit={submit}><h2>{id === null ? 'Add record' : 'Edit record'}</h2>
      {schema.fields.map(f => <label key={f.key}>{f.label}{f.required && ' *'}<input data-field={f.key} type={f.type || 'text'} min={f.type === 'number' ? 0 : undefined} max={f.type === 'number' ? 120 : undefined} required={f.required} value={form[f.key]} onChange={e => setField(f.key,e.target.value)}/></label>)}
      <div className="masterActions"><button className="primary" data-action="submit" disabled={saving}>{saving ? 'Saving…' : 'Save'}</button><button type="button" data-action="reset" onClick={reset}>Reset</button></div>
    </form>
    <div className="masterTable"><h2>{schema.title} list</h2><input data-action="search" placeholder={`Search ${kind}`} value={search} onChange={e => setSearch(e.target.value)}/>
      {loading ? <p>Loading…</p> : !filtered.length ? <p>No records found.</p> : <div className="masterTableScroll"><table><thead><tr>{schema.fields.map(f => <th key={f.key}>{f.label}</th>)}<th>Action</th></tr></thead><tbody>{filtered.map(r => <tr key={r.id}>{schema.fields.map(f => <td key={f.key}>{r[f.key] ?? '—'}</td>)}<td><button data-action="edit" onClick={() => { const next = Object.fromEntries(schema.fields.map(f => [f.key,String(r[f.key] ?? '')])); idRef.current = r.id; formRef.current = next; setId(r.id); setForm(next); setNotice(null); }}>Edit</button></td></tr>)}</tbody></table></div>}
    </div>
  </section>;
}
