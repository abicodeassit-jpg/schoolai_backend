import React, { useState } from 'react';
import { GraduationCap, BookOpen, FileQuestion, Languages, MessagesSquare, Eye, EyeOff, ArrowRight } from 'lucide-react';
import './login-page.css';
import './login-preview-match.css';

export default function LoginPage({ api, onLogin }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError('');
    try {
      const response = await fetch(`${api}/api/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: username.trim(), password }) });
      if (!response.ok) { setError(response.status === 401 ? 'Invalid username or password.' : 'Sign in is unavailable. Please try again.'); return; }
      const data = await response.json();
      if (!data.access_token) throw new Error('Invalid login response');
      sessionStorage.setItem('school-ai-demo-token', data.access_token);
      onLogin(data.access_token);
    } catch { setError('Could not connect to the sign in service. Please try again.'); }
    finally { setBusy(false); }
  }
  const features = [[MessagesSquare, 'Chat with school PDFs'], [FileQuestion, 'Generate important questions'], [BookOpen, 'Create exam-ready papers'], [Languages, 'Learn in multiple languages']];
  return <main className="loginPage"><section className="loginBrand" aria-label="AI Chat introduction">
    <div className="loginBrandMark"><GraduationCap size={30}/><span>AI Chat</span></div>
    <div className="loginBrandBody"><p className="loginEyebrow">AI DOCUMENT ASSISTANT</p><h1>Your AI Learning Partner</h1><p className="loginTagline">Learn smarter. Prepare better. Achieve more.</p>
    <div className="loginIllustration" role="img" aria-label="AI learning books illustration"/></div>
  </section><section className="loginCard"><div className="loginCardIcon"><GraduationCap size={28}/></div><h2>Sign in to AI Chat</h2><p>AI Document Assistant</p>
    <form onSubmit={submit}><label htmlFor="login-username">Username</label><input id="login-username" autoComplete="username" required value={username} onChange={e => setUsername(e.target.value)} placeholder="Enter your username"/>
    <label htmlFor="login-password">Password</label><div className="passwordField"><input id="login-password" type={visible ? 'text' : 'password'} autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)} placeholder="Enter your password"/><button type="button" aria-label={visible ? 'Hide password' : 'Show password'} onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={18}/> : <Eye size={18}/>}</button></div>
    {error && <p className="loginError" role="alert">{error}</p>}<button className="loginSubmit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}{!busy && <ArrowRight size={18}/>}</button></form>
  </section></main>;
}
