import SimpleText from "../SimpleText";
import { useState } from "react";
import { openDiscussion, sendDiscussionMessage } from "../../lib/api/track";

const ROLE = { teacher: "teacher", student: "student", peer: "peer" };

/** The unit's discussion: a conversation about one topic. Messages outside
 *  the topic are answered with a fixed notice and are not part of the thread. */
export default function Discussion({ trackId, unit, onChange }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const topic = unit.components.find((c) => c.kind === "discussion")?.topic;
  const thread = unit.discussion;

  async function run(fn) {
    setBusy(true);
    setError("");
    setNotice("");
    try { return await fn(); } catch (e) { setError(e.message); return null; } finally { setBusy(false); }
  }

  async function open() {
    if (await run(() => openDiscussion(trackId, unit.id))) await onChange();
  }

  async function send() {
    const r = await run(() => sendDiscussionMessage(trackId, unit.id, text));
    if (!r) return;
    if (r.accepted) setText(""); else setNotice(r.notice);
    await onChange();
  }

  if (!thread) {
    return (
      <div>
        <p className="cp-muted">דיון על הנושא: ״{topic}״. המורה פותח אותו בשאלה, ואפשר לדון רק בנושא הזה.</p>
        {error && <p role="alert" className="setup-error">{error}</p>}
        <button className="btn btn-primary" onClick={open} disabled={busy}>{busy ? "פותח..." : "פתח את הדיון"}</button>
      </div>
    );
  }

  return (
    <div className="disc">
      <p className="cp-muted">הדיון עוסק רק בנושא: ״{topic}״.</p>
      <div className="disc-thread">
        {thread.messages.map((m, i) => (
          <div key={i} className={"disc-msg " + ROLE[m.role]}>
            <div className="disc-name">{m.name}</div>
            <SimpleText text={m.text} />
          </div>
        ))}
      </div>
      {notice && <p className="um-warn">{notice}</p>}
      {error && <p role="alert" className="setup-error">{error}</p>}
      <div className="disc-form">
        <textarea dir="auto" rows={2} value={text} disabled={busy} maxLength={1000}
          placeholder="כתוב כאן תגובה או שאלה על הנושא..."
          onChange={(e) => setText(e.target.value)} />
        <button className="btn btn-primary" onClick={send} disabled={busy || !text.trim()}>
          {busy ? "שולח..." : "שלח"}
        </button>
      </div>
    </div>
  );
}
