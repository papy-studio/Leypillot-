import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

function ChartTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="chart-tooltip">
      <strong>{label}</strong>
      {payload.map((item) => (
        <span key={item.dataKey}><i style={{ backgroundColor: item.color }} />{item.name}: {item.value}</span>
      ))}
    </div>
  );
}

function RegulatoryTrendChart({ data }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={data} margin={{ top: 10, right: 8, left: -18, bottom: 0 }}>
        <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 5" vertical={false} />
        <XAxis dataKey="month" axisLine={false} tickLine={false} tick={{ fill: "var(--color-text-secondary)", fontSize: 12 }} dy={9} />
        <YAxis axisLine={false} tickLine={false} tick={{ fill: "var(--color-text-secondary)", fontSize: 12 }} />
        <Tooltip content={<ChartTooltip />} />
        <Area type="monotone" dataKey="confirmed" name="Confirmés" stroke="var(--color-accent)" strokeWidth={2} fill="var(--color-accent)" fillOpacity={0.12} activeDot={{ r: 4, strokeWidth: 0 }} />
        <Area type="monotone" dataKey="anticipated" name="Anticipés" stroke="var(--color-chart-secondary)" strokeWidth={2} strokeDasharray="5 4" fill="var(--color-chart-secondary)" fillOpacity={0.08} activeDot={{ r: 4, strokeWidth: 0 }} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export default RegulatoryTrendChart;
