import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import "./chatbot.css";
import "./upload.css";
import "./sidebar-genai.css";

const N8N_WEBHOOK_URL = "http://localhost:5678/webhook/school-chat";

function ChatbotPage({ onBack }) {
  const [input, setInput] = useState("");
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState([
    { role: "ai", text: "Hello! Ask about students, attendance, marks, fees or tasks." },
  ]);

  async function sendMessage(event) {
    event.preventDefault();
    const message = input.trim();
    if (!message || loading) return;

    setMessages((old) => [...old, { role: "user", text: message }]);
    setInput("");
    setLoading(true);

    try {
      const response = await fetch(N8N_WEBHOOK_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, userId: "admin" }),
      });

      if (!response.ok) throw new Error(`Webhook error: ${response.status}`);
      const data = await response.json();
      setMessages((old) => [
        ...old,
        { role: "ai", text: data.reply || "No response received." },
      ]);
    } catch (error) {
      setMessages((old) => [
        ...old,
        { role: "ai", text: "Unable to connect to the n8n webhook. Check that the workflow is Active." },
      ]);
    } finally {
      setLoading(false);
    }
  }

  async function uploadDocument(event) {
    const selected = event.target.files[0];
    if (!selected) return;
    setFile(selected);
    const formData = new FormData();
    formData.append("file", selected);
    try {
      const response = await fetch("http://127.0.0.1:8000/api/resources/upload", { method: "POST", body: formData });
      const data = await response.json();
      setMessages((old) => [...old, { role: "ai", text: data.success ? `${selected.name} uploaded successfully.` : "File upload failed." }]);
    } catch {
      setMessages((old) => [...old, { role: "ai", text: "Unable to upload file to backend." }]);
    }
  }

  return <div className="layout"><aside><div className="brand"><span className="brandIcon">✦</span><div><strong>AI Connector</strong><small>Data Integration</small></div></div><nav><a onClick={onBack}>▣ <span>Data Sources</span></a><a className="active">▤ <span>AI Chatbot</span></a></nav><div className="sideBottom"><div className="user"><div className="avatar">A</div><div><b>Admin User</b><small>Administrator</small></div></div></div></aside><main><header><div><p className="eyebrow">GEN AI</p><h1>AI Chatbot</h1><p className="muted">Upload a document and ask questions from it.</p></div><span className="secure">● n8n connected</span></header><section className="chatPanel"><div className="chatMessages">{messages.map((item, index) => <div key={index} className={item.role === "ai" ? "bubble aiBubble" : "bubble userBubble"}>{item.text}</div>)}{loading && <div className="bubble aiBubble">Thinking...</div>}</div><div className="uploadBar"><label className="uploadButton">＋ Upload document<input type="file" accept=".pdf,.csv,.xlsx,.xls,.json,.txt,.doc,.docx" onChange={uploadDocument}/></label>{file && <span>{file.name}</span>}</div><form className="chatInput" onSubmit={sendMessage}><input value={input} onChange={(event) => setInput(event.target.value)} placeholder="Ask about the uploaded document..."/><button className="primary" type="submit" disabled={loading}>Send</button></form></section></main></div>;
}

function App() {
  const [page, setPage] = useState("chatbot");
  return page === "chatbot" ? <ChatbotPage onBack={() => setPage("sources")} /> : <div className="layout"><aside><div className="brand"><span className="brandIcon">✦</span><div><strong>AI Connector</strong><small>Data Integration</small></div></div><nav><a className="active" onClick={() => setPage("sources")}>▣ <span>Data Sources</span></a><a onClick={() => setPage("chatbot")}>▤ <span>AI Chatbot</span></a></nav></aside><main><h1>Data Sources</h1><p className="muted">Open AI Chatbot from the sidebar to test the active n8n workflow.</p><button className="primary" onClick={() => setPage("chatbot")}>Open AI Chatbot</button></main></div>;
}

createRoot(document.getElementById("root")).render(<App />);
