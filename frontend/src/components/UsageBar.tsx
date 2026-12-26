import { percent } from "./format";

interface Props {
  label: string;
  used: number;
  cap: number;
  unit?: string;
  hideNumbers?: boolean;
}

export function UsageBar({ label, used, cap, unit = "", hideNumbers = false }: Props) {
  return (
    <div className={`stack${used >= cap ? " over" : ""}`} style={{ gap: 4 }}>
      {!hideNumbers && (
        <div className="row spread small">
          <span>{label}</span>
          <span className="muted">
            {used.toLocaleString()} / {cap.toLocaleString()} {unit}
          </span>
        </div>
      )}
      <div className="bar" role="progressbar" aria-label={label} aria-valuenow={percent(used, cap)} aria-valuemin={0} aria-valuemax={100}>
        <span style={{ width: `${percent(used, cap)}%` }} />
      </div>
    </div>
  );
}
