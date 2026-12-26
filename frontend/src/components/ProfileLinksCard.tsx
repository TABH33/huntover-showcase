import { useEffect, useState } from "react";

import { api } from "../api/client";
import { useBusy } from "../hooks/useBusy";
import { useResource } from "../hooks/useResource";
import { ErrorNote } from "./ErrorNote";

const LINK_FIELDS = [
  { key: "linkedin", label: "LinkedIn" },
  { key: "github", label: "GitHub" },
  { key: "portfolio", label: "Portfolio" },
] as const;

type LinkKey = (typeof LINK_FIELDS)[number]["key"];
type Profile = Record<string, unknown> & Record<LinkKey, string>;

export function ProfileLinksCard() {
  const profile = useResource(() => api.get<Profile>("/profile"));
  const [links, setLinks] = useState<Record<LinkKey, string>>({ linkedin: "", github: "", portfolio: "" });
  const [saved, setSaved] = useState(false);
  const { busy, error, run } = useBusy();

  useEffect(() => {
    if (profile.data) {
      setLinks({
        linkedin: profile.data.linkedin ?? "",
        github: profile.data.github ?? "",
        portfolio: profile.data.portfolio ?? "",
      });
    }
  }, [profile.data]);

  async function save() {
    if (!profile.data) return;
    const done = await run(async () => {
      await api.put("/profile", { ...profile.data, ...links });
    });
    setSaved(done);
  }

  if (profile.error) return <p className="muted small">Profile links need a profile: {profile.error}</p>;
  if (!profile.data) return null;

  return (
    <div className="card stack">
      <p className="muted small">Used by the assisted-apply browser extension to fill application forms.</p>
      {LINK_FIELDS.map(({ key, label }) => (
        <label key={key}>
          <span className="small muted">{label}</span>
          <input
            aria-label={label}
            value={links[key]}
            onChange={(event) => {
              setSaved(false);
              setLinks({ ...links, [key]: event.target.value });
            }}
            placeholder={key === "linkedin" ? "linkedin.com/in/your-name" : "https://"}
          />
        </label>
      ))}
      <div className="row">
        <button className="primary" disabled={busy} onClick={save}>
          Save links
        </button>
        {saved && <span className="muted small">Saved</span>}
      </div>
      <ErrorNote message={error} />
    </div>
  );
}
