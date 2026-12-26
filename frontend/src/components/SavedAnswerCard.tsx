import { useState } from "react";

import type { BankAnswer } from "../api/types";
import { AnswerEditor } from "./AnswerEditor";
import { CopyButton } from "./CopyButton";
import { formatDateTime } from "./format";

interface Props {
  item: BankAnswer;
  busy: boolean;
  onSave: (id: number, answer: string) => void;
  onDelete: (id: number) => void;
}

export function SavedAnswerCard({ item, busy, onSave, onDelete }: Props) {
  const [editing, setEditing] = useState(false);
  const used = item.last_used_at ? `Last used ${formatDateTime(item.last_used_at)}` : "Not used yet";

  return (
    <div className="stack" style={{ gap: 4 }}>
      <div className="row spread">
        <strong>{item.question}</strong>
        <span className="row">
          <CopyButton text={item.answer} />
          <button onClick={() => setEditing(true)} aria-label={`Edit ${item.question}`}>Edit</button>
          <button onClick={() => onDelete(item.id)} aria-label={`Delete ${item.question}`}>Delete</button>
        </span>
      </div>
      {editing ? (
        <AnswerEditor
          initial={item.answer}
          busy={busy}
          onSave={(answer) => {
            onSave(item.id, answer);
            setEditing(false);
          }}
          onCancel={() => setEditing(false)}
        />
      ) : (
        <p>{item.answer}</p>
      )}
      <p className="muted small">{used}</p>
    </div>
  );
}
