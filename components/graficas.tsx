// Lightweight SVG/CSS charts. They receive data already computed by the backend.
import type { Indicator, PeriodPoint, Risk } from '@/lib/types';

const fmt = (v: number | null | undefined, suffix = '') => v === null || v === undefined ? '—' : `${Math.round(v)}${suffix}`;

export function Kpi({ title, value, detail }: { title: string; value: string; detail?: string }) {
  return <article className="card kpi"><p>{title}</p><strong className="metric">{value}</strong>{detail && <p>{detail}</p>}</article>;
}

export function Trend({ value }: { value: number | null }) {
  if (value === null) return <>Sin tendencia aún</>;
  const mark = value > 0.5 ? '▲' : value < -0.5 ? '▼' : '■';
  return <>{mark} {value > 0 ? '+' : ''}{value.toFixed(1)} pts por periodo</>;
}

const riskLabels: Record<Risk, string> = {
  high: 'Atención prioritaria', medium: 'Seguimiento', none: 'En rango', no_data: 'Sin datos',
};
export function RiskBadge({ risk }: { risk: Risk }) {
  const icon = risk === 'high' ? '!' : risk === 'medium' ? '•' : risk === 'none' ? '✓' : '–';
  return <span className={`riesgo riesgo-${risk}`}><span aria-hidden="true">{icon}</span> {riskLabels[risk]}</span>;
}

/** Mean score per period (0-100) with participation under each cut. */
export function Evolution({ periods, title = 'Evolución del puntaje' }: { periods: PeriodPoint[]; title?: string }) {
  if (!periods.length) return <p>Aún no hay periodos con resultados.</p>;
  const width = 560, height = 220, m = { top: 22, right: 28, bottom: 30, left: 36 };
  const w = width - m.left - m.right, h = height - m.top - m.bottom;
  const x = (i: number) => m.left + (periods.length === 1 ? w / 2 : (i / (periods.length - 1)) * w);
  const y = (v: number) => m.top + h - (v / 100) * h;
  const points = periods.map((p, i) => ({ ...p, cx: x(i), cy: p.score === null ? null : y(p.score) }));
  const path = points.filter(p => p.cy !== null).map((p, i) => `${i ? 'L' : 'M'}${p.cx},${p.cy}`).join(' ');

  return <figure className="grafica">
    <figcaption>{title}</figcaption>
    <div className="grafica-scroll">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${title}: ${periods.map(p => `${p.period} ${fmt(p.score)}`).join(', ')}`}>
        {[0, 45, 60, 75, 100].map(v => <g key={v}>
          <line x1={m.left} x2={width - m.right} y1={y(v)} y2={y(v)} className="grid" />
          <text x={m.left - 6} y={y(v) + 4} textAnchor="end" className="eje">{v}</text>
        </g>)}
        <path d={path} className="linea" />
        {points.map(p => <g key={p.period} className="punto" tabIndex={0}>
          <title>{`${p.period}: puntaje ${fmt(p.score)}/100 · participación ${fmt(p.participation, ' %')} (${p.delivered} de ${p.assigned})`}</title>
          <rect x={p.cx - 28} y={m.top} width={56} height={h} className="hit" />
          {p.cy !== null && <>
            <circle cx={p.cx} cy={p.cy} r={5} />
            <text x={p.cx} y={p.cy - 10} textAnchor="middle" className="valor">{fmt(p.score)}</text>
          </>}
          <text x={p.cx} y={height - 10} textAnchor="middle" className="eje">{p.period}</text>
        </g>)}
      </svg>
    </div>
    <p className="grafica-nota">Participación: {periods.map(p => `${p.period} ${fmt(p.participation, ' %')}`).join(' · ')}</p>
  </figure>;
}

/** Horizontal 0-100 bars: current value, with a tick at the initial value. */
export function Bars({ items, title }: { items: Indicator[]; title: string }) {
  if (!items.length) return null;
  return <figure className="grafica">
    <figcaption>{title}</figcaption>
    <ul className="barras">
      {items.map(item => <li key={item.key} tabIndex={0}
        title={`${item.name}: ${fmt(item.current)}/100 ahora · ${fmt(item.initial)}/100 al inicio`}>
        <span className="barra-nombre">{item.name}</span>
        <span className="barra-pista">
          <span className="barra-valor" style={{ width: `${item.current ?? 0}%` }} />
          {item.initial !== null && <span className="barra-inicial" style={{ left: `${item.initial}%` }} aria-hidden="true" />}
        </span>
        <span className="barra-numero">{fmt(item.current)}</span>
      </li>)}
    </ul>
    <p className="grafica-nota"><span className="marca-inicial" aria-hidden="true" /> valor al inicio del ciclo</p>
  </figure>;
}

/** Students per level (ordinal: light = low, dark = high). */
export function Distribution({ distribution, levels }: { distribution: Record<string, number>; levels: string[] }) {
  const order = [...levels, 'Sin datos'].filter(n => distribution[n]);
  const total = order.reduce((s, n) => s + distribution[n], 0);
  if (!total) return null;
  const tone = (n: string) => n === 'Sin datos' ? 'nivel-sd' : `nivel-${levels.indexOf(n)}`;
  return <figure className="grafica">
    <figcaption>Alumnos por nivel</figcaption>
    <div className="distribucion" role="img" aria-label={order.map(n => `${n}: ${distribution[n]}`).join(', ')}>
      {order.map(n => <span key={n} className={tone(n)} style={{ flexGrow: distribution[n] }}
        title={`${n}: ${distribution[n]} alumnos (${Math.round(distribution[n] / total * 100)} %)`} />)}
    </div>
    <ul className="leyenda">
      {order.map(n => <li key={n}><span className={`muestra ${tone(n)}`} aria-hidden="true" />{n} <strong>{distribution[n]}</strong></li>)}
    </ul>
  </figure>;
}
