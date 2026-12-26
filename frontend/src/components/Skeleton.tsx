export function SkeletonCards({ count, tall = false, label }: { count: number; tall?: boolean; label: string }) {
  return (
    <div className={tall ? "panels" : "kpis"} role="status" aria-label={label}>
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className={`card skeleton ${tall ? "tall" : ""}`} aria-hidden="true">
          <span className="line short" />
          <span className="line wide" />
          <span className="line" />
        </div>
      ))}
    </div>
  );
}

export function SkeletonRows({ label }: { label: string }) {
  return (
    <div className="skeleton rows" role="status" aria-label={label}>
      <span className="line wide" />
      <span className="line wide" />
      <span className="line wide" />
    </div>
  );
}
