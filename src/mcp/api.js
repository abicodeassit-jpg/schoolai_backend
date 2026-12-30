const API = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');
const auth = () => ({ Authorization: `Bearer ${sessionStorage.getItem('school-ai-demo-token') || ''}`, 'Content-Type': 'application/json' });
export async function mcpRequest(path, options = {}) { const r = await fetch(`${API}${path}`, { ...options, headers: { ...auth(), ...(options.headers || {}) } }); const data = await r.json().catch(() => ({})); if (!r.ok) throw new Error(data.detail?.detail || data.detail || `Request failed (${r.status})`); return data; }
export const listConnectors = (search = '', page = 1) => mcpRequest(`/api/mcp/connectors?page=${page}&page_size=25&search=${encodeURIComponent(search)}`);
export const getConnector = id => mcpRequest(`/api/mcp/connectors/${id}`);
export const createConnector = body => mcpRequest('/api/mcp/connectors', { method: 'POST', body: JSON.stringify(body) });
export const updateConnector = (id, body) => mcpRequest(`/api/mcp/connectors/${id}`, { method: 'PUT', body: JSON.stringify(body) });
export const deleteConnector = id => mcpRequest(`/api/mcp/connectors/${id}`, { method: 'DELETE' });
export const setConnectorStatus = (id, active) => mcpRequest(`/api/mcp/connectors/${id}/status?is_active=${active}`, { method: 'PATCH' });
export const testConnector = id => mcpRequest(`/api/mcp/connectors/${id}/test`, { method: 'POST' });
export const discoverConnector = id => mcpRequest(`/api/mcp/connectors/${id}/discover`, { method: 'POST' });
export const listTools = () => mcpRequest('/api/mcp/tools');
export const refreshTool = id => mcpRequest(`/api/mcp/tools/${id}/refresh`, { method: 'POST' });
export const executeTool = (tool_name, arguments_) => mcpRequest('/api/mcp/client/execute', { method: 'POST', body: JSON.stringify({ tool_name, arguments: arguments_ }) });
export const mcpChat = (message, conversation_id) => mcpRequest('/api/mcp/chat', { method: 'POST', body: JSON.stringify({ message, conversation_id }) });
