import React, { useEffect, useState } from 'react';
import { Menu, X, GraduationCap, Moon, Sun, MessageCircle, ClipboardList, FileText, Plus, LogOut, MessagesSquare, Trash2 } from 'lucide-react';
import './mobile-chat.css';
import './drawer-design.css';
import './chat-history-actions.css';
import { MasterMenu } from './MasterModules';

export default function MobileChatNav() {
  const [open, setOpen] = useState(false);
  const [dark, setDark] = useState(() => localStorage.getItem('school-ai-theme') === 'dark');
  useEffect(() => {
    document.body.classList.toggle('mobileNavOpen', open);
    const close = event => { if (event.target.closest('.workspaceSidebar nav a, .workspaceSidebar .newChat, .workspaceSidebar .history a')) setOpen(false); };
    document.addEventListener('click', close);
    return () => { document.body.classList.remove('mobileNavOpen'); document.removeEventListener('click', close); };
  }, [open]);
  function theme() {
    const next = dark ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    localStorage.setItem('school-ai-theme', next);
    setDark(!dark);
    const toggle = document.querySelector('.workspaceSidebar .sideBottom .quiet');
    if (toggle && ((next === 'dark' && toggle.textContent.includes('Dark')) || (next === 'light' && toggle.textContent.includes('Light')))) toggle.click();
  }
  function activate(selector) { document.querySelector(`.workspaceSidebar ${selector}`)?.click(); setOpen(false); }
  const history = open ? Array.from(document.querySelectorAll('.workspaceSidebar .history a')) : [];
  return <><div className="mobileChatHeader"><button onClick={() => setOpen(true)} aria-label="Open navigation"><Menu size={22}/></button><strong><GraduationCap size={25}/> AI Chat</strong><button onClick={theme} aria-label="Toggle theme">{dark ? <Sun size={20}/> : <Moon size={20}/>}</button></div>
    {open && <><button className="mobileNavBackdrop" aria-label="Close navigation" onClick={() => setOpen(false)}/><section className="mobileDrawer" aria-label="Navigation">
      <div className="drawerBrand"><span><GraduationCap size={26}/></span><div><strong>AI Chat</strong><small>AI Document Assistant</small></div><button onClick={() => setOpen(false)} aria-label="Close navigation"><X size={20}/></button></div>
      <button className="drawerNew" onClick={() => activate('.newChat')}><Plus size={19}/> New chat</button>
      <nav>{[[MessageCircle,'AI Chat'],[ClipboardList,'Question Paper'],[FileText,'Documents']].map(([Icon,label],i) => <button key={label} className={document.querySelectorAll('.workspaceSidebar nav a')[i]?.classList.contains('active') ? 'selected' : ''} onClick={() => activate(`nav a:nth-child(${i+1})`)}><Icon size={20}/>{label}</button>)}<MasterMenu api={(import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')}/></nav>
      <div className="drawerHistory"><h3>Recent conversations</h3>{history.map((link,i) => <div className="chatHistoryRow" key={i}><button onClick={() => { link.click(); setOpen(false); }}><MessagesSquare size={17}/><span>{link.textContent}</span></button><button className="drawerDelete" aria-label={`Delete ${link.textContent}`} onClick={() => { link.parentElement?.querySelector('button')?.click(); setOpen(false); }}><Trash2 size={15}/></button></div>)}</div>
      <div className="drawerFooter"><button onClick={theme}>{dark ? <Sun size={20}/> : <Moon size={20}/>} Theme <span>{dark ? 'Dark' : 'Light'}</span></button><button onClick={() => activate('.sideBottom .quiet:last-child')}><LogOut size={20}/> Sign out</button></div>
    </section></>}
  </>;
}
