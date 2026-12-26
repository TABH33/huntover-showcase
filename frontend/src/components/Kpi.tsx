import type { ReactNode } from "react";

interface KpiProps {
  label: string;
  value: ReactNode;
  unit?: string;
  note?: ReactNode;
  tone?: "up" | "due";
  children?: ReactNode;
}

export function Kpi({ label, value, unit, note, tone, children }: KpiProps) {
  return (
    <div className="card kpi">
      <p className="label">{label}</p>
      <p className="value">
        <span>{value}</span>
        {unit && <span className="of">{unit}</span>}
      </p>
      {note && <p className={`note ${tone ?? ""}`}>{note}</p>}
      {children}
    </div>
  );
}

export function Meter({ used, cap, label }: { used: number; cap: number; label: string }) {
  const percent = cap > 0 ? Math.min(100, Math.round((used / cap) * 100)) : 0;
  return (
    <div className="meter" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}>
      <span style={{ width: `${percent}%` }} />
    </div>
  );
}
