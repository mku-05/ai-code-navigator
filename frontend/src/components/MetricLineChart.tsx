import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

type Series = {
  key: string;
  label: string;
  color: string;
};

export function MetricLineChart({
  data,
  xKey,
  series,
}: {
  data: Record<string, number | string | undefined>[];
  xKey: string;
  series: Series[];
}) {
  if (!data.length) {
    return <div className="rounded-2xl border border-slate-800 bg-slate-950/50 p-6 text-sm text-slate-400">No curve data available.</div>;
  }

  return (
    <div className="h-80 w-full rounded-2xl border border-slate-800 bg-slate-950/50 p-4">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 12, right: 12, left: 0, bottom: 8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey={xKey} stroke="#94a3b8" tick={{ fill: "#94a3b8", fontSize: 12 }} />
          <YAxis stroke="#94a3b8" tick={{ fill: "#94a3b8", fontSize: 12 }} />
          <Tooltip
            contentStyle={{ background: "#020617", border: "1px solid #334155", borderRadius: 12 }}
            formatter={(value: number, name: string) => [
              typeof value === "number" ? value.toFixed(4) : String(value),
              name,
            ]}
          />
          <Legend />
          {series.map((entry) => (
            <Line
              key={entry.key}
              type="monotone"
              dataKey={entry.key}
              stroke={entry.color}
              strokeWidth={2}
              dot={false}
              name={entry.label}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
