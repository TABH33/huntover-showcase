import { Link } from "react-router-dom";

export function JobLink({ id, children }: { id: number | null; children: string }) {
  if (id === null) return <>{children}</>;
  return (
    <Link to={`/jobs/${id}`} className="job-link">
      {children}
    </Link>
  );
}
