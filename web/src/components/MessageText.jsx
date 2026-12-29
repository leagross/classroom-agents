import SimpleText from "./SimpleText";

/** The words of one chat message. The teacher and the classmates write with Markdown
 *  (steps in bold, lists, numbered points) and the browser would show it as one run of text
 *  with the asterisks in it; the student's own message is shown as typed, line breaks kept. */
export default function MessageText({ text, isUser }) {
  if (isUser) return <div className="msg-text user-text">{text}</div>;
  return <div className="msg-text"><SimpleText text={text} /></div>;
}
