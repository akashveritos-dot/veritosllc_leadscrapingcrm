import {CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis} from 'recharts';
import {dataVars} from '@astryxdesign/core/theme/dataTokens.stylex';
import {ACTIVITY_SERIES, dayLabel, type ActivityDay} from '../crm';

// Astryx's validated categorical order, assigned by series and never cycled.
const COLORS = [
  dataVars['--color-data-categorical-blue'],
  dataVars['--color-data-categorical-orange'],
  dataVars['--color-data-categorical-purple'],
  dataVars['--color-data-categorical-green'],
];

/** Daily CRM activity, one line per kind. Decorative for screen readers: the page offers the same data as a table. */
export default function ActivityChart({days}: {days: ActivityDay[]}) {
  const data = days.map(d => ({...d, label: dayLabel(d.date)}));
  return (
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={data} accessibilityLayer>
        <CartesianGrid vertical={false} stroke={dataVars['--color-data-neutral']} strokeOpacity={0.25} />
        <XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={24} />
        <YAxis allowDecimals={false} tickLine={false} axisLine={false} width={32} />
        <Tooltip />
        <Legend />
        {ACTIVITY_SERIES.map((s, i) => (
          <Line key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={COLORS[i]} strokeWidth={2} dot={false} activeDot={{r: 4}} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
