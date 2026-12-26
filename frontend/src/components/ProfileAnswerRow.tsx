import { useState } from "react";

import type { ProfileAnswer } from "../api/types";

interface Props {
  item: ProfileAnswer;
  busy: boolean;
  onSave: (field: string, answer: string) => void;
}

export function ProfileAnswerRow({ item, busy, onSave }: Props) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(item.answer);

  function save() {
    onSave(item.field, value);
    setEditing(false);
  }

  return (
    <div className="row spread">
      <span>{item.question}</span>
      {editing ? (
        <span className="row">
          {item.kind === "choice" ? (
            <select aria-label={item.question} value={value} onChange={(event) => setValue(event.target.value)}>
              <option>Yes</option>
              <option>No</option>
            </select>
          ) : (
            <input aria-label={item.question} value={value} onChange={(event) => setValue(event.target.value)} />
          )}
          <button disabled={busy} onClick={save}>Save</button>
        </span>
      ) : (
        <span className="row">
          <strong>{item.answer || "Not answered yet"}</strong>
          <button aria-label={`Edit ${item.question}`} onClick={() => setEditing(true)}>Edit</button>
        </span>
      )}
    </div>
  );
}
