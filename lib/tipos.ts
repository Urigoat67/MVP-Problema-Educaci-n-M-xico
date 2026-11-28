// Tipos de las respuestas del backend (FastAPI). Ningún dato se define aquí.

export type Rol = 'admin' | 'director' | 'docente' | 'alumno';

export type Usuario = {
  id: number;
  nombre_completo: string;
  username: string;
  rol: Rol;
  plantel_id: number | null;
  plantel_nombre: string | null;
};

export type Criterio = { clave: string; nombre: string; habilidad: string; maximo: number; campo: string; ayuda: string };
export type Opcion = { clave: string; nombre: string };

export type Catalogo = {
  criterios: Criterio[];
  puntaje_maximo: number;
  materias: string[];
  niveles: { nombre: string; minimo: number }[];
  ayudas: Opcion[];
  modalidades: string[];
  periodo_actual: string;
};

export type Propuesta = Record<string, string>;

export type RetoResumen = { id: number; slug: string; titulo: string; materias: string[] };
export type Reto = RetoResumen & {
  lectura: string | null;
  consigna: string;
  enunciado: string;
  ejemplos: { propuesta: Propuesta; pregunta: string }[];
};

export type Grupo = {
  id: number;
  nombre: string;
  grado: string | null;
  materia: string | null;
  horario: string | null;
  total_alumnos: number;
};
export type Alumno = { id: number; nombre_completo: string };

export type Seccion = { titulo: string; texto: string };

export type Evaluacion = {
  puntajes: Record<string, number>;
  observaciones: Record<string, string>;
  acierto: string;
  siguiente_paso: string;
  fuente: 'ia' | 'demo';
  resultado_id?: number | null;
};

// Analítica ------------------------------------------------------------------
export type Alerta = { tipo: string; mensaje: string };
export type PuntoPeriodo = { periodo: string; puntaje: number | null; participacion: number; entregados: number; asignados: number };
export type Indicador = { clave: string; nombre: string; actual: number | null; inicial: number | null };
export type Riesgo = 'alto' | 'medio' | 'ninguno' | 'sin_datos';

export type PerfilAlumno = {
  alumno_id: number;
  nombre: string;
  grupo: string | null;
  puntaje: number | null;
  nivel: string;
  participacion: number;
  tendencia: number | null;
  riesgo: Riesgo;
  periodos: PuntoPeriodo[];
  materias: Indicador[];
  habilidades: Indicador[];
  fortaleza: Indicador | null;
  area_de_mejora: Indicador | null;
  materia_a_reforzar: string | null;
  alertas: Alerta[];
  recomendaciones: string[];
  metas: string[];
  reto_sugerido: RetoResumen | null;
  retos_completados: number[];
};

export type FilaAlumno = {
  alumno_id: number;
  nombre: string;
  grupo_id: number;
  grupo: string;
  puntaje: number | null;
  nivel: string;
  participacion: number;
  tendencia: number | null;
  riesgo: Riesgo;
  area_de_mejora: string | null;
  alertas: Alerta[];
};

export type ResumenGrupo = {
  grupo_id: number;
  nombre: string;
  grado: string | null;
  docente: string | null;
  alumnos: number;
  puntaje: number | null;
  nivel: string;
  participacion: number;
  tendencia: number | null;
  en_riesgo: number;
};

export type Panorama = {
  titulo: string;
  alumnos: number;
  puntaje: number | null;
  nivel: string;
  participacion: number;
  tendencia: number | null;
  en_riesgo: number;
  distribucion_niveles: Record<string, number>;
  periodos: PuntoPeriodo[];
  materias: Indicador[];
  habilidades: Indicador[];
  estrategia: string | null;
  nota: string;
};
export type TableroGrupo = Panorama & { grupo: ResumenGrupo; filas: FilaAlumno[] };
export type TableroEscuela = Panorama & { grupos: ResumenGrupo[]; prioritarios: FilaAlumno[] };

export type FilaClasificacion = { posicion: number; nombre: string; puntos: number; yo: boolean };
