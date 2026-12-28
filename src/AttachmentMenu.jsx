import React, { useEffect, useRef, useState } from 'react';
import { Plus, Paperclip } from 'lucide-react';
import './attachment-menu.css';

export default function AttachmentMenu({ onUpload }) {
  const [open, setOpen] = useState(false);
  const root = useRef(null);
  const file = useRef(null);
  useEffect(() => {
    if (!open) return;
    const close = e => { if (!root.current?.contains(e.target)) setOpen(false); };
    const key = e => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('pointerdown', close);
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('pointerdown', close); document.removeEventListener('keydown', key); };
  }, [open]);
  return <div className="attachmentMenu" ref={root}>
    <button className="attachmentPlus" type="button" aria-label="Add attachment" aria-expanded={open} onClick={() => setOpen(!open)}><Plus size={21}/></button>
    {open && <div className="attachmentPopup"><button type="button" onClick={() => { file.current?.click(); setOpen(false); }}><Paperclip size={19}/><span>Upload PDF<small>Choose a file from your device</small></span></button></div>}
    <input ref={file} type="file" accept="application/pdf,.pdf" hidden onChange={e => { onUpload(e); e.target.value = ''; }}/>
  </div>;
}
