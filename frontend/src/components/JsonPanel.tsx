export function JsonPanel({ title, value }: { title: string; value: unknown }) {
  return (
    <div className="app-card overflow-hidden">
      <div className="border-b border-slate-800 px-4 py-3 text-sm font-medium text-slate-300">{title}</div>
      <pre className="max-h-[34rem] overflow-auto p-4 text-xs leading-6 text-slate-200">{JSON.stringify(value, null, 2)}</pre>
    </div>
  );
}
