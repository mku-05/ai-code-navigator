export function MetricCard({
  label,
  value,
  detail,
}: {
  label: string;
  value: string | number;
  detail?: string;
}) {
  return (
    <div className="app-card p-4">
      <div className="app-label">{label}</div>
      <div className="mt-2 break-words text-3xl font-semibold text-white">{value}</div>
      {detail ? <div className="mt-2 text-sm text-slate-400">{detail}</div> : null}
    </div>
  );
}
