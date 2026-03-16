export function StatusBadge({ status }: { status: string }) {
  const tone =
    status === "completed"
      ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
      : status === "failed"
        ? "border-rose-500/40 bg-rose-500/10 text-rose-300"
        : status === "running"
          ? "border-sky-500/40 bg-sky-500/10 text-sky-300"
          : status === "stopping"
            ? "border-amber-500/40 bg-amber-500/10 text-amber-300"
            : "border-slate-700 bg-slate-900 text-slate-300";

  return <span className={`rounded-full border px-3 py-1 text-xs uppercase tracking-wide ${tone}`}>{status}</span>;
}
