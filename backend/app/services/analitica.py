"""Análisis del nivel educativo a partir de los resultados registrados.

Todo se calcula con reglas explícitas sobre las entregas evaluadas con la
rúbrica (comprensión, datos, operaciones y conclusión). No se usan datos
socioeconómicos ni la IA decide niveles: las alertas y recomendaciones son
orientativas y explicables para el docente, el alumno y la dirección.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalogo import CORTES_NIVEL, CRITERIOS, NIVELES
from app.models import Grupo, Resultado, Usuario

RUBRICA: dict[str, int] = {c["clave"]: c["maximo"] for c in CRITERIOS}
HABILIDADES: dict[str, str] = {c["clave"]: c["habilidad"] for c in CRITERIOS}
PUNTAJE_MAXIMO = sum(RUBRICA.values())

# Umbrales de las alertas.
TENDENCIA_DESCENSO = -3.0  # puntos por periodo
PARTICIPACION_MINIMA = 60.0  # % de retos entregados en el último periodo
PUNTAJE_MATERIA_BAJO = 45.0

NOTA = (
    "Indicadores orientativos calculados con las entregas registradas y la rúbrica "
    "de Aula de Retos. Apoyan, pero no sustituyen, el juicio docente."
)

ESTRATEGIA_DOCENTE = {
    "comprension": "Antes de resolver, pide que reformulen la pregunta con sus palabras y señalen qué se pide.",
    "datos": "Practica separar datos útiles de datos que sobran y pide que anoten las unidades de cada cantidad.",
    "operaciones": "Pide que escriban cada operación y expliquen por qué la eligieron; apóyate en material concreto o dibujos.",
    "conclusion": "Pide cerrar cada respuesta con «Mi respuesta es… porque…» y comprobar el resultado con otra estrategia.",
}

CONSEJO_ALUMNO = {
    "comprension": "Antes de empezar, escribe con tus palabras qué te pide el reto.",
    "datos": "Haz una lista con los datos que vas a usar y tacha los que no sirven.",
    "operaciones": "Escribe cada operación que hagas y por qué la elegiste.",
    "conclusion": "Termina tu respuesta con «Mi respuesta es… porque…» y compruébala.",
}


def nivel(puntaje: float | None) -> str:
    if puntaje is None or pd.isna(puntaje):
        return "Sin datos"
    for nombre, minimo in reversed(list(zip(NIVELES, CORTES_NIVEL))):
        if puntaje >= minimo:
            return nombre
    return NIVELES[0]


def _r(valor: float | None) -> float | None:
    if valor is None or pd.isna(valor):
        return None
    return round(float(valor), 1)


# Carga ----------------------------------------------------------------------
COLUMNAS = ["alumno_id", "grupo_id", "materia", "periodo", "fecha", "entregado", *RUBRICA]


def cargar(
    db: Session,
    *,
    alumno_ids: Iterable[int] | None = None,
    grupo_ids: Iterable[int] | None = None,
) -> pd.DataFrame:
    stmt = select(*(getattr(Resultado, c) for c in COLUMNAS))
    if alumno_ids is not None:
        stmt = stmt.where(Resultado.alumno_id.in_(list(alumno_ids)))
    if grupo_ids is not None:
        stmt = stmt.where(Resultado.grupo_id.in_(list(grupo_ids)))
    return preparar(pd.DataFrame(db.execute(stmt).all(), columns=COLUMNAS))


def preparar(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza puntajes a 0-100 y ordena los periodos por su primera fecha."""
    df = df.copy()
    df["entregado"] = df["entregado"].astype(bool)
    crudo = df[list(RUBRICA)].apply(pd.to_numeric, errors="coerce")
    df["puntaje"] = crudo.sum(axis=1, min_count=len(RUBRICA)) / PUNTAJE_MAXIMO * 100
    for clave, maximo in RUBRICA.items():
        df[clave] = crudo[clave] / maximo * 100
    df.loc[~df["entregado"], [*RUBRICA, "puntaje"]] = np.nan
    if len(df):
        df["orden"] = df.groupby("periodo")["fecha"].transform("min").rank(method="dense").astype(int)
    else:
        df["orden"] = pd.Series(dtype=int)
    return df


# Métricas por alumno (vectorizadas) -----------------------------------------
def _periodos_alumno(df: pd.DataFrame) -> pd.DataFrame:
    """Una fila por alumno y periodo: entregas, puntaje medio y habilidades."""
    return (
        df.groupby(["alumno_id", "orden", "periodo"])
        .agg(
            asignados=("entregado", "size"),
            entregados=("entregado", "sum"),
            puntaje=("puntaje", "mean"),
            **{c: (c, "mean") for c in RUBRICA},
        )
        .reset_index()
        .sort_values(["alumno_id", "orden"])
    )


def _pendientes(tabla: pd.DataFrame, clave: str, x: str, y: str) -> pd.Series:
    """Pendiente de mínimos cuadrados de `y` contra `x` para cada `clave` (≥2 puntos)."""
    t = tabla.dropna(subset=[y])
    xs, ys = t[x].astype(float), t[y].astype(float)
    a = pd.DataFrame({"k": t[clave], "x": xs, "y": ys, "xx": xs * xs, "xy": xs * ys}).groupby("k")
    s = a.agg(n=("x", "size"), sx=("x", "sum"), sy=("y", "sum"), sxx=("xx", "sum"), sxy=("xy", "sum"))
    den = s["n"] * s["sxx"] - s["sx"] ** 2
    return ((s["n"] * s["sxy"] - s["sx"] * s["sy"]) / den).where((s["n"] >= 2) & (den != 0))


def _primero_y_ultimo(tabla: pd.DataFrame, claves: list[str], columna: str) -> tuple[pd.Series, pd.Series]:
    t = tabla.dropna(subset=[columna]).groupby(claves)[columna]
    return t.first(), t.last()


def _punto(periodo: str, puntaje, entregados, asignados) -> dict:
    return {
        "periodo": periodo,
        "puntaje": _r(puntaje),
        "participacion": _r(entregados / asignados * 100) if asignados else 0.0,
        "entregados": int(entregados),
        "asignados": int(asignados),
    }


def metricas(df: pd.DataFrame) -> dict[int, dict]:
    """Calcula de una vez las métricas de todos los alumnos presentes en `df`."""
    if df.empty:
        return {}
    pa = _periodos_alumno(df)
    tendencia = _pendientes(pa, "alumno_id", "orden", "puntaje")
    _, puntaje = _primero_y_ultimo(pa, ["alumno_id"], "puntaje")
    habilidades = {c: _primero_y_ultimo(pa, ["alumno_id"], c) for c in RUBRICA}
    pm = (
        df.groupby(["alumno_id", "materia", "orden"])["puntaje"].mean()
        .reset_index().sort_values("orden")
    )
    mat_ini, mat_act = _primero_y_ultimo(pm, ["alumno_id", "materia"], "puntaje")
    materias_de = pm.groupby("alumno_id")["materia"].unique()

    salida = {}
    for alumno_id, sub in pa.groupby("alumno_id"):
        periodos = [_punto(f.periodo, f.puntaje, f.entregados, f.asignados) for f in sub.itertuples()]
        materias = sorted(
            (
                {"clave": m, "nombre": m, "actual": _r(mat_act.get((alumno_id, m))),
                 "inicial": _r(mat_ini.get((alumno_id, m)))}
                for m in materias_de[alumno_id]
            ),
            key=lambda x: x["nombre"],
        )
        salida[int(alumno_id)] = {
            "puntaje": _r(puntaje.get(alumno_id)),
            "tendencia": _r(tendencia.get(alumno_id)),
            "periodos": periodos,
            "habilidades": [
                {"clave": c, "nombre": HABILIDADES[c],
                 "actual": _r(habilidades[c][1].get(alumno_id)), "inicial": _r(habilidades[c][0].get(alumno_id))}
                for c in RUBRICA
            ],
            "materias": materias,
        }
    return salida


VACIO = {"puntaje": None, "tendencia": None, "periodos": [], "habilidades": [], "materias": []}


def _extremos(indicadores: list[dict]) -> tuple[dict | None, dict | None]:
    con_dato = [h for h in indicadores if h["actual"] is not None]
    if not con_dato:
        return None, None
    return max(con_dato, key=lambda h: h["actual"]), min(con_dato, key=lambda h: h["actual"])


def _alertas(m: dict) -> list[dict]:
    puntaje, tendencia = m["puntaje"], m["tendencia"]
    ultimo = m["periodos"][-1] if m["periodos"] else None
    if ultimo is None or puntaje is None:
        return [{"tipo": "sin_datos", "mensaje": "Todavía no hay entregas evaluadas."}]
    alertas = []
    if nivel(puntaje) == NIVELES[0]:
        alertas.append({"tipo": "nivel_bajo", "mensaje": f"Nivel bajo en el periodo más reciente ({puntaje:.0f}/100)."})
    if tendencia is not None and tendencia <= TENDENCIA_DESCENSO:
        alertas.append({"tipo": "descenso", "mensaje": f"El puntaje baja {abs(tendencia):.0f} puntos por periodo."})
    if ultimo["participacion"] < PARTICIPACION_MINIMA:
        alertas.append({
            "tipo": "participacion",
            "mensaje": f"Entregó {ultimo['entregados']} de {ultimo['asignados']} retos en {ultimo['periodo']}.",
        })
    bajas = [x["nombre"] for x in m["materias"] if x["actual"] is not None and x["actual"] < PUNTAJE_MATERIA_BAJO]
    if bajas:
        lista = bajas[0] if len(bajas) == 1 else ", ".join(bajas[:-1]) + f" y {bajas[-1]}"
        alertas.append({"tipo": "materia", "mensaje": f"Puntaje bajo en {lista}."})
    return alertas


def _riesgo(alertas: list[dict]) -> str:
    tipos = {a["tipo"] for a in alertas}
    if "sin_datos" in tipos:
        return "sin_datos"
    if len(alertas) >= 2 or {"nivel_bajo", "descenso"} <= tipos:
        return "alto"
    return "medio" if alertas else "ninguno"


# Perfil individual ------------------------------------------------------------
def perfil_alumno(df: pd.DataFrame, alumno: Usuario, grupo: str | None, *, para_alumno: bool) -> dict:
    """Perfil completo de un alumno. `para_alumno` cambia el tono de las sugerencias."""
    m = metricas(df[df["alumno_id"] == alumno.id]).get(alumno.id, VACIO)
    fortaleza, mejora = _extremos(m["habilidades"])
    _, materia_floja = _extremos(m["materias"])
    alertas = _alertas(m)
    ultimo = m["periodos"][-1] if m["periodos"] else None
    tendencia = m["tendencia"]

    recomendaciones: list[str] = []
    metas: list[str] = []
    if mejora:
        recomendaciones.append((CONSEJO_ALUMNO if para_alumno else ESTRATEGIA_DOCENTE)[mejora["clave"]])
        objetivo = min(100, int(np.ceil((mejora["actual"] + 10) / 5) * 5))
        metas.append(f"Subir «{mejora['nombre']}» de {mejora['actual']:.0f} a {objetivo} en el próximo periodo.")
    if materia_floja:
        recomendaciones.append(
            f"Practica con un reto extra de {materia_floja['nombre']}."
            if para_alumno
            else f"Asigna práctica adicional de {materia_floja['nombre']}, su materia con menor puntaje "
                 f"({materia_floja['actual']:.0f})."
        )
    if ultimo and ultimo["entregados"] < ultimo["asignados"]:
        faltan = ultimo["asignados"] - ultimo["entregados"]
        recomendaciones.append(
            f"Te faltan {faltan} retos por entregar en {ultimo['periodo']}. ¡Tú puedes!"
            if para_alumno
            else f"Revisa con el alumno (y su familia si hace falta) los {faltan} retos sin entregar de {ultimo['periodo']}."
        )
        metas.append(f"Entregar todos los retos de {ultimo['periodo']}.")
    if para_alumno and tendencia is not None and tendencia > 0:
        recomendaciones.append(f"¡Vas mejorando! Subes {tendencia:.0f} puntos por periodo.")

    return {
        "alumno_id": alumno.id,
        "nombre": alumno.nombre_completo,
        "grupo": grupo,
        "puntaje": m["puntaje"],
        "nivel": nivel(m["puntaje"]),
        "participacion": ultimo["participacion"] if ultimo else 0.0,
        "tendencia": tendencia,
        "riesgo": _riesgo(alertas),
        "periodos": m["periodos"],
        "materias": m["materias"],
        "habilidades": m["habilidades"],
        "fortaleza": fortaleza,
        "area_de_mejora": mejora,
        "materia_a_reforzar": materia_floja["nombre"] if materia_floja else None,
        "alertas": alertas,
        "recomendaciones": recomendaciones,
        "metas": metas,
    }


# Conjuntos (grupo, docente, plantel) -------------------------------------------
def _filas_alumnos(df: pd.DataFrame, grupo: Grupo) -> list[dict]:
    todas = metricas(df)
    filas = []
    for alumno in sorted((a for a in grupo.alumnos if a.activo), key=lambda a: a.nombre_completo):
        m = todas.get(alumno.id, VACIO)
        _, mejora = _extremos(m["habilidades"])
        alertas = _alertas(m)
        filas.append({
            "alumno_id": alumno.id,
            "nombre": alumno.nombre_completo,
            "grupo_id": grupo.id,
            "grupo": grupo.nombre,
            "puntaje": m["puntaje"],
            "nivel": nivel(m["puntaje"]),
            "participacion": m["periodos"][-1]["participacion"] if m["periodos"] else 0.0,
            "tendencia": m["tendencia"],
            "riesgo": _riesgo(alertas),
            "area_de_mejora": mejora["nombre"] if mejora else None,
            "alertas": alertas,
        })
    return filas


_ORDEN_RIESGO = {"alto": 0, "medio": 1, "sin_datos": 2, "ninguno": 3}


def _ordenar_por_prioridad(filas: list[dict]) -> list[dict]:
    return sorted(filas, key=lambda f: (_ORDEN_RIESGO[f["riesgo"]], f["puntaje"] if f["puntaje"] is not None else -1))


def _indicadores_conjunto(df: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """Habilidades y materias de un conjunto: promedio del primer y último periodo con datos."""
    if df.empty:
        return [], []
    por_orden = df.groupby("orden")[[*RUBRICA, "puntaje"]].mean()
    habilidades = []
    for c in RUBRICA:
        s = por_orden[c].dropna()
        habilidades.append({"clave": c, "nombre": HABILIDADES[c],
                            "actual": _r(s.iloc[-1]) if len(s) else None,
                            "inicial": _r(s.iloc[0]) if len(s) else None})
    pm = df.groupby(["materia", "orden"])["puntaje"].mean().reset_index().sort_values("orden")
    ini, act = _primero_y_ultimo(pm, ["materia"], "puntaje")
    materias = [{"clave": m, "nombre": m, "actual": _r(act.get(m)), "inicial": _r(ini.get(m))}
                for m in sorted(df["materia"].unique())]
    return habilidades, materias


def _panorama(df: pd.DataFrame, filas: list[dict], titulo: str) -> dict:
    periodos = []
    if not df.empty:
        g = (
            _periodos_alumno(df).groupby(["orden", "periodo"])
            .agg(puntaje=("puntaje", "mean"), entregados=("entregados", "sum"), asignados=("asignados", "sum"))
            .reset_index().sort_values("orden")
        )
        periodos = [_punto(f.periodo, f.puntaje, f.entregados, f.asignados) for f in g.itertuples()]
    puntajes = [f["puntaje"] for f in filas if f["puntaje"] is not None]
    puntaje = _r(np.mean(puntajes)) if puntajes else None
    serie = pd.DataFrame({"k": 0, "x": range(len(periodos)), "y": [p["puntaje"] for p in periodos]})
    tendencia = _pendientes(serie, "k", "x", "y").get(0) if periodos else None
    habilidades, materias = _indicadores_conjunto(df)
    _, mejora = _extremos(habilidades)
    distribucion = {n: 0 for n in (*NIVELES, "Sin datos")}
    for f in filas:
        distribucion[f["nivel"]] += 1
    return {
        "titulo": titulo,
        "alumnos": len(filas),
        "puntaje": puntaje,
        "nivel": nivel(puntaje),
        "participacion": periodos[-1]["participacion"] if periodos else 0.0,
        "tendencia": _r(tendencia),
        "en_riesgo": sum(f["riesgo"] == "alto" for f in filas),
        "distribucion_niveles": distribucion,
        "periodos": periodos,
        "materias": materias,
        "habilidades": habilidades,
        "estrategia": (
            f"Habilidad más débil: {mejora['nombre'].lower()} ({mejora['actual']:.0f}/100). "
            + ESTRATEGIA_DOCENTE[mejora["clave"]]
        ) if mejora else None,
        "nota": NOTA,
    }


def _resumen_grupo(grupo: Grupo, panorama: dict) -> dict:
    return {
        "grupo_id": grupo.id,
        "nombre": grupo.nombre,
        "grado": grupo.grado,
        "docente": grupo.docente.nombre_completo if grupo.docente else None,
        "alumnos": panorama["alumnos"],
        "puntaje": panorama["puntaje"],
        "nivel": panorama["nivel"],
        "participacion": panorama["participacion"],
        "tendencia": panorama["tendencia"],
        "en_riesgo": panorama["en_riesgo"],
    }


def tablero_grupo(db: Session, grupo: Grupo) -> dict:
    df = cargar(db, grupo_ids=[grupo.id])
    filas = _filas_alumnos(df, grupo)
    panorama = _panorama(df, filas, grupo.nombre)
    return {**panorama, "grupo": _resumen_grupo(grupo, panorama), "filas": _ordenar_por_prioridad(filas)}


def tablero_escuela(db: Session, grupos: list[Grupo], titulo: str, prioritarios: int = 10) -> dict:
    """Tablero agregado de varios grupos (docente: sus grupos; dirección: el plantel)."""
    df = cargar(db, grupo_ids=[g.id for g in grupos])
    todas: list[dict] = []
    resumenes = []
    for grupo in sorted(grupos, key=lambda g: (g.grado or "", g.nombre)):
        sub = df[df["grupo_id"] == grupo.id]
        filas = _filas_alumnos(sub, grupo)
        resumenes.append(_resumen_grupo(grupo, _panorama(sub, filas, grupo.nombre)))
        todas.extend(filas)
    panorama = _panorama(df, todas, titulo)
    urgentes = [f for f in _ordenar_por_prioridad(todas) if f["riesgo"] == "alto"]
    return {**panorama, "grupos": resumenes, "prioritarios": urgentes[:prioritarios]}


def clasificacion(df: pd.DataFrame, alumnos: list[Usuario], yo: int, materia: str | None) -> list[dict]:
    """Posiciones del grupo por puntaje actual. Solo se muestra el nombre del propio alumno."""
    todas = metricas(df)
    filas = []
    for a in alumnos:
        m = todas.get(a.id, VACIO)
        if materia:
            valor = next((x["actual"] for x in m["materias"] if x["nombre"] == materia), None)
        else:
            valor = m["puntaje"]
        if valor is None:
            continue
        iniciales = ". ".join(p[0] for p in a.nombre_completo.split()[:2]) + "."
        filas.append({"nombre": a.nombre_completo if a.id == yo else iniciales, "puntos": valor, "yo": a.id == yo})
    filas.sort(key=lambda f: -f["puntos"])
    for f in filas:  # empates comparten lugar
        f["posicion"] = 1 + sum(o["puntos"] > f["puntos"] for o in filas)
    return filas
