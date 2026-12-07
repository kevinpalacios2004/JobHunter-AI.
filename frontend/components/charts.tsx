"use client";

import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const PRIMARY = "oklch(0.55 0.17 160)";
const GRID = "oklch(0.91 0.006 250)";
const AXIS = { fontSize: 11, fill: "oklch(0.52 0.02 260)" };

export function JobsPerDayChart({ data }: { data: { date: string; count: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="date" tick={AXIS} tickFormatter={(d: string) => d.slice(5)} />
        <YAxis allowDecimals={false} tick={AXIS} />
        <Tooltip formatter={(v) => [v, "Vacantes"]} />
        <Line type="monotone" dataKey="count" stroke={PRIMARY} strokeWidth={2} dot={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function ScoreDistributionChart({ data }: { data: { bucket: number; count: number }[] }) {
  const rows = data.map((d) => ({ label: `${d.bucket}-${d.bucket + 9}%`, count: d.count }));
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={rows} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="label" tick={AXIS} />
        <YAxis allowDecimals={false} tick={AXIS} />
        <Tooltip formatter={(v) => [v, "Vacantes"]} />
        <Bar dataKey="count" fill={PRIMARY} radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}
