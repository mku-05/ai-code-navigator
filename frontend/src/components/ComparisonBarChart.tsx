import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

type DataPoint = {
  name: string;
  value: number;
};

const palette = ["#38bdf8", "#22c55e", "#a78bfa", "#f59e0b", "#f97316", "#ef4444", "#14b8a6", "#f43f5e"];

export function ComparisonBarChart({
  data,
  valueLabel,
}: {
  data: DataPoint[];
  valueLabel: string;
}) {
  if (!data.length) {
    return <div className="rounded-2xl border border-slate-800 bg-slate-950/50 p-6 text-sm text-slate-400">No chart data available.</div>;
  }

  return (
    <div className="h-80 w-full rounded-2xl border border-slate-800 bg-slate-950/50 p-4">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 12, right: 12, left: 0, bottom: 8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="name" stroke="#94a3b8" tick={{ fill: "#94a3b8", fontSize: 12 }} />
          <YAxis stroke="#94a3b8" tick={{ fill: "#94a3b8", fontSize: 12 }} />
          <Tooltip
            cursor={{ fill: "rgba(56, 189, 248, 0.08)" }}
            contentStyle={{ background: "#020617", border: "1px solid #334155", borderRadius: 12 }}
            formatter={(value: number) => [value.toFixed(4), valueLabel]}
          />
          <Bar dataKey="value" radius={[8, 8, 0, 0]}>
            {data.map((entry, index) => (
              <Cell key={entry.name} fill={palette[index % palette.length]} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
