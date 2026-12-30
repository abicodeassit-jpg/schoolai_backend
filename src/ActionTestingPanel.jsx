import React, { useEffect, useState } from 'react';
import { actionNames, actionRegistry, executeAction } from './action-engine';
import './action-testing-panel.css';

export default function ActionTestingPanel() {
  const [screens, setScreens] = useState(actionRegistry.getScreens()); const [action, setAction] = useState('get_form_schema');
  const [route, setRoute] = useState('/students'); const [values, setValues] = useState('{"student_name":"Arun","age":"12","class_name":"7"}'); const [query, setQuery] = useState(''); const [output, setOutput] = useState(null); const [pending, setPending] = useState(null);
  useEffect(() => actionRegistry.subscribe(() => setScreens(actionRegistry.getScreens())), []);
  async function run(confirmed = false) { const params = { route }; if (action === 'fill_form') { try { params.values = JSON.parse(values); } catch { return setOutput({ success: false, error: 'Values must be valid JSON.' }); } } if (action === 'search_records') params.query = query; if (action === 'submit_form') params.confirmed = confirmed; const response = await executeAction(action, params); setOutput(response); if (response.confirmationRequired) setPending(params); else setPending(null); }
  return <aside className="actionPanel"><h3>Action testing</h3><label>Action<select value={action} onChange={e => setAction(e.target.value)}>{actionNames.map(name => <option key={name}>{name}</option>)}</select></label><label>Screen<select value={route} onChange={e => setRoute(e.target.value)}>{screens.map(screen => <option key={screen.route} value={screen.route}>{screen.name}</option>)}</select></label>{action === 'fill_form' && <label>Values (JSON)<textarea value={values} onChange={e => setValues(e.target.value)}/></label>}{action === 'search_records' && <label>Query<input value={query} onChange={e => setQuery(e.target.value)}/></label>}<button className="primary" onClick={() => run()}>Run action</button>{pending && <button className="primary confirmAction" onClick={() => run(true)}>Confirm and save</button>}{output && <pre>{JSON.stringify(output, null, 2)}</pre>}</aside>;
}
