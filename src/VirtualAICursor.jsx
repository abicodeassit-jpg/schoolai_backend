import React,{useEffect,useState} from 'react';
import {createPortal} from 'react-dom';
import {cursorState} from './virtual-cursor';
import './virtual-ai-cursor.css';
export default function VirtualAICursor(){const[state,setState]=useState(cursorState.get());useEffect(()=>cursorState.subscribe(setState),[]);if(!state.active||!state.target||!document.body)return null;return createPortal(<div className="virtualAiCursor" style={{left:`${state.target.x}px`,top:`${state.target.y}px`}} aria-hidden="true"><span className="aiPointer">➤</span><b>AI Agent</b><small>{state.progress}</small></div>,document.body);}
