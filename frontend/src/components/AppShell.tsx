import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";

const navItems = [
  { to: "/", label: "Dashboard", caption: "Overview" },
  { to: "/coding-agent", label: "Coding Agent", caption: "Test code navigation" },
  { to: "/data-prep", label: "Data Prep", caption: "Download, build, audit" },
  { to: "/training", label: "Training", caption: "Runs and loss curves" },
  { to: "/evaluation", label: "Evaluation", caption: "Benchmarks and holdouts" },
  { to: "/playground", label: "Query Playground", caption: "Live API inspection" },
];

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <div className="mx-auto grid min-h-screen max-w-[1600px] lg:grid-cols-[280px_1fr]">
        <aside className="border-r border-slate-800 bg-slate-950/95 px-5 py-6">
          <div className="mb-8">
            <div className="text-2xl font-semibold text-white">SDI Workbench</div>
            <div className="mt-2 text-sm text-slate-400">
              Frontend control plane for data prep, training, evaluation, and live query inspection.
            </div>
          </div>
          <nav className="space-y-2">
            {navItems.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `block rounded-2xl border px-4 py-3 transition ${
                    isActive
                      ? "border-sky-500/50 bg-sky-500/10"
                      : "border-slate-800 bg-slate-900/40 hover:border-slate-700"
                  }`
                }
              >
                <div className="font-medium text-white">{item.label}</div>
                <div className="mt-1 text-xs text-slate-400">{item.caption}</div>
              </NavLink>
            ))}
          </nav>
        </aside>
        <div className="min-w-0">
          <header className="border-b border-slate-800 bg-slate-950/80 px-6 py-4 backdrop-blur">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="text-sm uppercase tracking-[0.2em] text-sky-300">Semantic Decomposition Index</div>
                <div className="mt-1 text-sm text-slate-400">Main React workbench for the SDI training and benchmark loop.</div>
              </div>
              <div className="rounded-full border border-slate-700 bg-slate-900 px-4 py-2 text-xs text-slate-300">
                Backend API expected at `127.0.0.1:8080`
              </div>
            </div>
          </header>
          <main className="flex flex-col gap-6 px-6 py-6">{children}</main>
        </div>
      </div>
    </div>
  );
}
