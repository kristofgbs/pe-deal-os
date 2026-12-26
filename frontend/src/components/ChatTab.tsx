import { useState, useEffect, useRef, type FormEvent } from "react";
import { Send, RefreshCw, Bot } from "lucide-react";
import { api } from "../api";
import type { ChatMessage, Deal } from "../types";

export default function ChatTab() {
  const [deals, setDeals] = useState<Deal[]>([]);
  const [selectedDealId, setSelectedDealId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const messagesEnd = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.listDeals().then(setDeals).catch(() => {});
  }, []);

  // Always keep the newest question / answer in view, after the DOM has painted.
  useEffect(() => {
    const box = messagesEnd.current?.parentElement;
    if (box) box.scrollTop = box.scrollHeight;
  }, [messages, sending]);

  const suggestions = [
    selectedDealId ? "Summarise this deal." : "Summarise the pipeline.",
    "Which deals have an EBITDA alert?",
    "What does the data room say about customer concentration?",
    "Show the latest audit events.",
  ];

  const send = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || sending) return;
    setMessages((prev) => [...prev, { role: "user", content: trimmed }]);
    setInput("");
    setSending(true);
    try {
      const reply = await api.chat({ message: trimmed, deal_id: selectedDealId });
      setMessages((prev) => [...prev, reply]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: `Error: ${(err as Error).message}` },
      ]);
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void send(input);
  };

  const privacyBadge = (m: ChatMessage) => {
    if (!m.privacy) return null;
    const conf = m.privacy.startsWith("CONFIDENTIAL");
    return (
      <span className={`pill ${conf ? "conf" : "ok"}`} style={{ fontSize: "10px" }}>
        {m.privacy}
      </span>
    );
  };

  return (
    <div className="chat-layout">
      <div className="section-head">
        <div className="section-title-row">
          <Bot size={20} color="#2563eb" />
          <div>
            <div className="section-title">Deal assistant</div>
            <div className="section-sub">Ask about deals, documents and the audit trail</div>
          </div>
        </div>
        <div className="chat-scope">
          <label htmlFor="chat-deal" className="field-label" style={{ marginBottom: 0 }}>
            Scope
          </label>
          <select
            id="chat-deal"
            value={selectedDealId ?? ""}
            onChange={(e) => setSelectedDealId(e.target.value ? Number(e.target.value) : null)}
            className="deal-select"
          >
            <option value="">All deals</option>
            {deals.map((d) => (
              <option key={d.id} value={d.id}>
                {d.company_name} ({d.kbo_number})
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="chat-messages">
        {messages.length === 0 && (
          <div className="empty">
            <h3>Ask the deal assistant</h3>
            <div className="empty-sub">
              Answers are grounded in the deal database and the data room. Confidential
              questions stay on the EU model tier.
            </div>
            <div className="suggestions">
              {suggestions.map((s) => (
                <button key={s} className="suggestion" onClick={() => void send(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`chat-msg ${m.role}`}>
            <div className="chat-bubble">
              {m.content}
              {m.role === "assistant" && m.citations && m.citations.length > 0 && (
                <div className="chat-cites">
                  {m.citations.map((c, ci) => (
                    <span key={ci} className="cite">
                      {c}
                    </span>
                  ))}
                </div>
              )}
            </div>
            <div className="chat-meta">
              <span>{m.role === "user" ? "You" : "PE Deal OS"}</span>
              {m.role === "assistant" && m.tier_label && (
                <>
                  <span className="tier-chip">MODEL TIER · {m.tier_label}</span>
                  {privacyBadge(m)}
                  {m.policy_fallback && (
                    <span className="pill warn" style={{ fontSize: "10px" }}>
                      policy fallback
                    </span>
                  )}
                  {m.mock_mode !== undefined && <span>{m.mock_mode ? "mock" : "live"}</span>}
                </>
              )}
            </div>
          </div>
        ))}
        {sending && (
          <div className="chat-msg assistant">
            <div className="chat-bubble typing">Thinking…</div>
          </div>
        )}
        <div ref={messagesEnd} />
      </div>

      <div className="chat-input-wrap">
        <form onSubmit={handleSubmit}>
          <input
            className="chat-input"
            placeholder={
              selectedDealId
                ? "Ask about this deal…"
                : "Ask about the pipeline or data room…"
            }
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={sending}
            maxLength={2000}
            aria-label="Message the deal assistant"
          />
          <button type="submit" className="btn primary" disabled={sending || !input.trim()}>
            {sending ? <RefreshCw size={16} /> : <Send size={16} />}
            Send
          </button>
        </form>
      </div>
    </div>
  );
}
