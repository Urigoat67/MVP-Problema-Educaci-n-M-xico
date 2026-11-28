// Gráficas ligeras en SVG/CSS. Reciben los datos ya calculados por el backend.
import type { Indicador, PuntoPeriodo, Riesgo } from '@/lib/tipos';

const fmt = (v: number | null | undefined, sufijo = '') => v === null || v === undefined ? '—' : `${Math.round(v)}${sufijo}`;

export function Kpi({ titulo, valor, detalle }: { titulo: string; valor: string; detalle?: string }) {
  return <article className="card kpi"><p>{titulo}</p><strong className="metric">{valor}</strong>{detalle && <p>{detalle}</p>}</article>;
}

export function Tendencia({ valor }: { valor: number | null }) {
  if (valor === null) return <>Sin tendencia aún</>;
  const signo = valor > 0.5 ? '▲' : valor < -0.5 ? '▼' : '■';
  return <>{signo} {valor > 0 ? '+' : ''}{valor.toFixed(1)} pts por periodo</>;
}

const etiquetasRiesgo: Record<Riesgo, string> = {
  alto: 'Atención prioritaria', medio: 'Seguimiento', ninguno: 'En rango', sin_datos: 'Sin datos',
};
export function InsigniaRiesgo({ riesgo }: { riesgo: Riesgo }) {
  const icono = riesgo === 'alto' ? '!' : riesgo === 'medio' ? '•' : riesgo === 'ninguno' ? '✓' : '–';
  return <span className={`riesgo riesgo-${riesgo}`}><span aria-hidden="true">{icono}</span> {etiquetasRiesgo[riesgo]}</span>;
}

/** Puntaje promedio por periodo (0-100) con la participación debajo de cada corte. */
export function Evolucion({ periodos, titulo = 'Evolución del puntaje' }: { periodos: PuntoPeriodo[]; titulo?: string }) {
  if (!periodos.length) return <p>Aún no hay periodos con resultados.</p>;
  const ancho = 560, alto = 220, m = { top: 18, right: 24, bottom: 30, left: 36 };
  const w = ancho - m.left - m.right, h = alto - m.top - m.bottom;
  const x = (i: number) => m.left + (periodos.length === 1 ? w / 2 : (i / (periodos.length - 1)) * w);
  const y = (v: number) => m.top + h - (v / 100) * h;
  const puntos = periodos.map((p, i) => ({ ...p, cx: x(i), cy: p.puntaje === null ? null : y(p.puntaje) }));
  const trazo = puntos.filter(p => p.cy !== null).map((p, i) => `${i ? 'L' : 'M'}${p.cx},${p.cy}`).join(' ');

  return <figure className="grafica">
    <figcaption>{titulo}</figcaption>
    <div className="grafica-scroll">
      <svg viewBox={`0 0 ${ancho} ${alto}`} role="img" aria-label={`${titulo}: ${periodos.map(p => `${p.periodo} ${fmt(p.puntaje)}`).join(', ')}`}>
        {[0, 45, 60, 75, 100].map(v => <g key={v}>
          <line x1={m.left} x2={ancho - m.right} y1={y(v)} y2={y(v)} className="grid" />
          <text x={m.left - 6} y={y(v) + 4} textAnchor="end" className="eje">{v}</text>
        </g>)}
        <path d={trazo} className="linea" />
        {puntos.map(p => <g key={p.periodo} className="punto" tabIndex={0}>
          <title>{`${p.periodo}: puntaje ${fmt(p.puntaje)}/100 · participación ${fmt(p.participacion, ' %')} (${p.entregados} de ${p.asignados})`}</title>
          <rect x={p.cx - 28} y={m.top} width={56} height={h} className="hit" />
          {p.cy !== null && <>
            <circle cx={p.cx} cy={p.cy} r={5} />
            <text x={p.cx} y={p.cy - 10} textAnchor="middle" className="valor">{fmt(p.puntaje)}</text>
          </>}
          <text x={p.cx} y={alto - 10} textAnchor="middle" className="eje">{p.periodo}</text>
        </g>)}
      </svg>
    </div>
    <p className="grafica-nota">Participación: {periodos.map(p => `${p.periodo} ${fmt(p.participacion, ' %')}`).join(' · ')}</p>
  </figure>;
}

/** Barras horizontales 0-100: valor actual, con una marca en el valor inicial. */
export function Barras({ items, titulo }: { items: Indicador[]; titulo: string }) {
  if (!items.length) return null;
  return <figure className="grafica">
    <figcaption>{titulo}</figcaption>
    <ul className="barras">
      {items.map(item => <li key={item.clave} tabIndex={0}
        title={`${item.nombre}: ${fmt(item.actual)}/100 ahora · ${fmt(item.inicial)}/100 al inicio`}>
        <span className="barra-nombre">{item.nombre}</span>
        <span className="barra-pista">
          <span className="barra-valor" style={{ width: `${item.actual ?? 0}%` }} />
          {item.inicial !== null && <span className="barra-inicial" style={{ left: `${item.inicial}%` }} aria-hidden="true" />}
        </span>
        <span className="barra-numero">{fmt(item.actual)}</span>
      </li>)}
    </ul>
    <p className="grafica-nota"><span className="marca-inicial" aria-hidden="true" /> valor al inicio del ciclo</p>
  </figure>;
}

/** Cuántos alumnos hay en cada nivel (ordinal: tono claro = bajo, oscuro = alto). */
export function Distribucion({ distribucion, niveles }: { distribucion: Record<string, number>; niveles: string[] }) {
  const orden = [...niveles, 'Sin datos'].filter(n => distribucion[n]);
  const total = orden.reduce((s, n) => s + distribucion[n], 0);
  if (!total) return null;
  const tono = (n: string) => n === 'Sin datos' ? 'nivel-sd' : `nivel-${niveles.indexOf(n)}`;
  return <figure className="grafica">
    <figcaption>Alumnos por nivel</figcaption>
    <div className="distribucion" role="img" aria-label={orden.map(n => `${n}: ${distribucion[n]}`).join(', ')}>
      {orden.map(n => <span key={n} className={tono(n)} style={{ flexGrow: distribucion[n] }}
        title={`${n}: ${distribucion[n]} alumnos (${Math.round(distribucion[n] / total * 100)} %)`} />)}
    </div>
    <ul className="leyenda">
      {orden.map(n => <li key={n}><span className={`muestra ${tono(n)}`} aria-hidden="true" />{n} <strong>{distribucion[n]}</strong></li>)}
    </ul>
  </figure>;
}
