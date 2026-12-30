const ACTIONS = new Set(['navigate_page', 'get_form_schema', 'fill_form', 'reset_form', 'submit_form', 'search_records']);
const screens = new Map();
const forms = new Map();
const listeners = new Set();
const populatedForms = new Set();
async function discoverAuthorizedScreens() {
  if (screens.size) return;
  const api = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');
  try {
    const response = await fetch(`${api}/api/screens`, { headers: { Authorization: `Bearer ${sessionStorage.getItem('school-ai-demo-token')}` } });
    if (response.ok) { const items = await response.json(); if (Array.isArray(items)) actionRegistry.registerScreens(items); }
  } catch { /* navigation will return a structured permission error */ }
}

export const actionRegistry = {
  registerScreens(items) { items.forEach(item => screens.set(item.route, item)); listeners.forEach(fn => fn()); return [...screens.values()]; },
  getScreens() { return [...screens.values()]; },
  registerForm(route, controller) { forms.set(route, controller); listeners.forEach(fn => fn()); return () => { if (forms.get(route) === controller) forms.delete(route); listeners.forEach(fn => fn()); }; },
  getForm(route) { return forms.get(route); },
  subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); }
};
export function validateCurrentForm(route = window.location.pathname) {
  const form = forms.get(route); if (!form) return result(false, { error: 'Target form is not registered.', code: 'FORM_NOT_READY' });
  const schema = form.getFormSchema(); const missing = schema.fields.filter(field => field.required && !String(document.querySelector(`[data-master="${route.slice(1)}"] [data-field="${field.key}"]`)?.value || '').trim()).map(field => field.key);
  if (missing.length) return result(false, { error: `Required fields are empty: ${missing.join(', ')}`, code: 'REQUIRED_FIELDS_EMPTY', fields: missing });
  return result(true, { schema });
}

const result = (ok, data = {}) => ({ success: ok, ...data });
function validParams(params, keys = []) { return params && typeof params === 'object' && keys.every(key => Object.prototype.hasOwnProperty.call(params, key)); }
async function waitForForm(route, timeout = 3000) {
  const started = Date.now();
  while (!forms.has(route) && Date.now() - started < timeout) await new Promise(resolve => setTimeout(resolve, 25));
  return forms.get(route);
}
async function waitForScreen(route, timeout = 3000) {
  await discoverAuthorizedScreens();
  const started = Date.now();
  const normalize = value => { const clean = String(value || '').replace(/\/$/, '') || '/'; return clean.replace(/s$/, ''); };
  while (!screens.has(route) && Date.now() - started < timeout) await new Promise(resolve => setTimeout(resolve, 25));
  if (screens.has(route)) return screens.get(route);
  const normalized = normalize(route);
  return [...screens.values()].find(screen => normalize(screen.route) === normalized);
}
function activeRoute(route) { return window.location.pathname === route; }
function visibleField(route, key) { const element = document.querySelector(`[data-master="${route.slice(1)}"] [data-field="${key}"]`); return element && element.getClientRects().length > 0 && !element.disabled ? element : null; }
async function requireForm(route, values = {}) {
  if (!activeRoute(route)) return result(false, { error: `Navigate to ${route} before executing this action.`, code: 'NAVIGATION_REQUIRED', route });
  const form = await waitForForm(route);
  if (!form) return result(false, { error: 'Target form is not registered.', code: 'FORM_NOT_READY', route });
  const schema = form.getFormSchema();
  const fields = Object.keys(values);
  const unknown = fields.filter(key => !schema.fields.some(field => field.key === key));
  if (unknown.length) return result(false, { error: `Unknown form field: ${unknown.join(', ')}`, code: 'FIELD_NOT_FOUND', fields: unknown });
  const unavailable = fields.filter(key => !visibleField(route, key));
  if (unavailable.length) return result(false, { error: `Form field is not visible: ${unavailable.join(', ')}`, code: 'FIELD_NOT_VISIBLE', fields: unavailable });
  return result(true, { form, schema });
}

export async function executeAction(name, params = {}) {
  if (!ACTIONS.has(name)) return result(false, { error: 'Unknown action.', code: 'INVALID_ACTION' });
  try {
    if (name === 'navigate_page') {
      if (!validParams(params, ['route'])) return result(false, { error: 'route is required.', code: 'INVALID_PARAMETERS' });
      const route = String(params.route).trim();
      const screen = await waitForScreen(route);
      if (!screen) return result(false, { error: `Screen is not authorized. Registered routes: ${[...screens.keys()].join(', ') || 'none'}.`, code: 'SCREEN_FORBIDDEN', route });
      window.location.assign(screen.route);
      return result(true, { action: name, route: screen.route });
    }
    const route = params.route || window.location.pathname;
    if (!screens.has(route)) return result(false, { error: 'Screen is not authorized.', code: 'SCREEN_FORBIDDEN' });
    if (!activeRoute(route)) return result(false, { error: `Target screen ${route} is not active.`, code: 'NAVIGATION_REQUIRED', route });
    const form = await waitForForm(route);
    if (!form) return result(false, { error: 'Target form is not ready.', code: 'FORM_NOT_READY' });
    if (name === 'get_form_schema') return result(true, { action: name, schema: form.getFormSchema() });
    if (name === 'fill_form') {
      if (!validParams(params, ['values']) || !params.values || typeof params.values !== 'object') return result(false, { error: 'values must be an object.', code: 'INVALID_PARAMETERS' });
      const check = await requireForm(route, params.values); if (!check.success) return check;
      check.form.fillForm(params.values); await new Promise(resolve => requestAnimationFrame(resolve));
      const mismatched = Object.entries(params.values).filter(([key,value]) => String(visibleField(route,key)?.value ?? '') !== String(value ?? ''));
      if (mismatched.length) return result(false, { error: 'Form values were not applied.', code: 'FORM_VALUE_MISMATCH', fields: mismatched.map(([key]) => key) });
      populatedForms.add(route);
      return result(true, { action: name, fields: Object.keys(params.values) });
    }
    if (name === 'reset_form') { form.resetForm(); populatedForms.delete(route); return result(true, { action: name }); }
    if (name === 'search_records') {
      if (!validParams(params, ['query']) || typeof params.query !== 'string') return result(false, { error: 'query must be a string.', code: 'INVALID_PARAMETERS' });
      form.searchRecords(params.query); return result(true, { action: name, query: params.query });
    }
    if (name === 'submit_form') {
      if (!populatedForms.has(route)) return result(false, { error: 'Fill and validate the form before requesting save confirmation.', code: 'FILL_REQUIRED' });
      const current = validateCurrentForm(route); if (!current.success) return current;
      if (params.confirmed !== true) return result(false, { error: 'Explicit confirmation is required before saving.', code: 'CONFIRMATION_REQUIRED', confirmationRequired: true });
      await form.submitForm(); populatedForms.delete(route); return result(true, { action: name, saved: true });
    }
  } catch (error) { return result(false, { error: error.message || 'Action failed.', code: 'ACTION_FAILED' }); }
}

export const actionNames = [...ACTIONS];
