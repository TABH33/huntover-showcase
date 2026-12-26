import { useState } from "react";

import { api } from "../api/client";
import type { AnswerBook, AnswerSuggestion } from "../api/types";
import { AnswerEditor } from "../components/AnswerEditor";
import { ErrorNote } from "../components/ErrorNote";
import { Page } from "../components/Page";
import { ProfileLinksCard } from "../components/ProfileLinksCard";
import { ReplaceCvCard } from "../components/ReplaceCvCard";
import { ProfileAnswerRow } from "../components/ProfileAnswerRow";
import { SavedAnswerCard } from "../components/SavedAnswerCard";
import { useBusy } from "../hooks/useBusy";
import { useResource } from "../hooks/useResource";

const SOURCE_NOTES: Record<AnswerSuggestion["source"], string> = {
  profile: "Suggested from your profile",
  bank: "Suggested from your saved answers",
  adapted: "Adapted from your saved answers: check it before saving",
  none: "No saved answer covers this yet",
};

export function AnswersPage() {
  const book = useResource(() => api.get<AnswerBook>("/answers"));
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [note, setNote] = useState("");
  const { busy, error, run } = useBusy();

  async function suggest() {
    await run(async () => {
      const found = await api.post<AnswerSuggestion>("/answers/suggest", { question });
      setAnswer(found.answer);
      setNote(found.reason || SOURCE_NOTES[found.source]);
    });
  }

  async function saveNew() {
    if (await run(() => api.post("/answers", { question, answer }))) {
      setQuestion("");
      setAnswer("");
      setNote("");
      book.reload();
    }
  }

  async function saveFor(text: string, body: string) {
    if (await run(() => api.post("/answers", { question: text, answer: body }))) book.reload();
  }

  async function edit(id: number, body: string) {
    if (await run(() => api.put(`/answers/${id}`, { answer: body }))) book.reload();
  }

  async function editProfile(field: string, body: string) {
    if (await run(() => api.put(`/answers/profile/${field}`, { answer: body }))) book.reload();
  }

  async function remove(id: number) {
    if (await run(() => api.delete(`/answers/${id}`))) book.reload();
  }

  return (
    <Page title="Answer bank" subtitle="Screener answers, saved once and reused" error={book.error} loading={book.loading && !book.data}>
      <div className="card stack">
        <label>
          <span className="small muted">A screener question from an application</span>
          <input value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="What is your notice period?" />
        </label>
        <label>
          <span className="small muted">Your answer</span>
          <textarea aria-label="Your answer" value={answer} onChange={(event) => setAnswer(event.target.value)} />
        </label>
        {note && <p className="small muted">{note}</p>}
        <div className="row">
          <button className="primary" disabled={busy || question.trim() === "" || answer.trim() === ""} onClick={saveNew}>
            Save answer
          </button>
          <button disabled={busy || question.trim() === ""} onClick={suggest}>Suggest</button>
        </div>
        <ErrorNote message={error} />
      </div>

      {book.data && (
        <>
          <h2>From your profile</h2>
          <div className="card stack">
            {book.data.from_profile.length === 0 && <p className="muted">Import a CV to fill these from your profile.</p>}
            {book.data.from_profile.map((item) => (
              <ProfileAnswerRow key={`${item.field}:${item.answer}`} item={item} busy={busy} onSave={editProfile} />
            ))}
          </div>

          <h2>Profile links</h2>
          <ProfileLinksCard />

          <h2>CV</h2>
          <ReplaceCvCard />

          <h2>Saved answers</h2>
          <div className="card stack">
            {book.data.saved.length === 0 && <p className="muted">Nothing saved yet.</p>}
            {book.data.saved.map((item) => (
              <SavedAnswerCard key={`${item.id}:${item.updated_at}`} item={item} busy={busy} onSave={edit} onDelete={remove} />
            ))}
          </div>

          {book.data.unanswered.length > 0 && (
            <>
              <h2>Common questions</h2>
              <div className="stack">
                {book.data.unanswered.map((text) => (
                  <div key={text} className="card stack">
                    <strong>{text}</strong>
                    <p className="muted small">Not answered yet</p>
                    <AnswerEditor initial="" busy={busy} onSave={(body) => saveFor(text, body)} />
                  </div>
                ))}
              </div>
            </>
          )}
        </>
      )}
    </Page>
  );
}
