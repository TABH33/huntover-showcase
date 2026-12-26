import { useState } from "react";

interface Props {
  initial: string;
  busy: boolean;
  onSave: (answer: string) => void;
  onCancel?: () => void;
}

export function AnswerEditor({ initial, busy, onSave, onCancel }: Props) {
  const [text, setText] = useState(initial);
  return (
    <div className="stack">
      <textarea aria-label="Your answer" value={text} onChange={(event) => setText(event.target.value)} />
      <div className="row">
        <button className="primary" disabled={busy || text.trim() === ""} onClick={() => onSave(text)}>
          Save answer
        </button>
        {onCancel && <button onClick={onCancel}>Cancel</button>}
      </div>
    </div>
  );
}
