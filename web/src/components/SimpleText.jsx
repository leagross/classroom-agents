import { Fragment } from "react";

/** Just enough Markdown for written study material: ## headings, lists,
 *  ``` code blocks, task checkboxes and **bold**. Everything is rendered as React text, never
 *  as HTML, so nothing in the material can inject markup. */
function inline(text) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? <b key={i}>{part.slice(2, -2)}</b> : <Fragment key={i}>{part}</Fragment>
  );
}

/** One list item; a Markdown task ("[ ] ...") gets a real checkbox to tick while working. */
function item(text, key) {
  const task = text.match(/^\[([ xX])\]\s+(.*)$/);
  if (!task) return <li key={key}>{inline(text)}</li>;
  return (
    <li key={key} className="st-task">
      <label><input type="checkbox" defaultChecked={task[1] !== " "} /> {inline(task[2])}</label>
    </li>
  );
}

export default function SimpleText({ text }) {
  const lines = (text || "").split("\n");
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith("```")) {
      const code = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) code.push(lines[i++]);
      i++;
      out.push(<pre key={out.length} className="st-code" dir="ltr"><code>{code.join("\n")}</code></pre>);
    } else if (/^#{1,4}\s/.test(line)) {
      out.push(<h4 key={out.length} className="st-h">{inline(line.replace(/^#+\s/, ""))}</h4>);
      i++;
    } else if (/^\s*([-*]|\d+\.)\s/.test(line)) {
      const ordered = /^\s*\d+\./.test(line);
      const items = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s/.test(lines[i]) && /^\s*\d+\./.test(lines[i]) === ordered) items.push(lines[i++].replace(/^\s*([-*]|\d+\.)\s/, ""));
      const Tag = ordered ? "ol" : "ul";
      out.push(<Tag key={out.length}>{items.map(item)}</Tag>);
    } else if (!line.trim()) {
      i++;
    } else {
      const para = [];
      while (i < lines.length && lines[i].trim() && !/^(```|#{1,4}\s|\s*([-*]|\d+\.)\s)/.test(lines[i])) para.push(lines[i++]);
      out.push(<p key={out.length}>{inline(para.join(" "))}</p>);
    }
  }
  return <div className="st">{out}</div>;
}
