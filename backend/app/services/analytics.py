"""Educational-level analysis built from recorded challenge results.

Everything is computed with explicit rules over rubric-evaluated deliveries
(understanding, data, strategy, conclusion). No socioeconomic data is used and
the AI never decides levels: alerts and recommendations are explainable hints
for teachers, students and school leadership. User-facing text is Spanish.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import CRITERIA, LEVEL_MINIMUMS, LEVELS, MAX_SCORE, NO_DATA, RUBRIC
from app.models import ChallengeResult, Grupo, Usuario

SKILLS: dict[str, str] = {c["key"]: c["skill"] for c in CRITERIA}

# Alert thresholds.
DECLINE_THRESHOLD = -3.0  # points per period
MIN_PARTICIPATION = 60.0  # % of challenges delivered in the latest period
LOW_SUBJECT_SCORE = 45.0

NOTE = (
    "Indicadores orientativos calculados con las entregas registradas y la rúbrica "
    "de Aula de Retos. Apoyan, pero no sustituyen, el juicio docente."
)

TEACHER_STRATEGY = {
    "understanding": "Antes de resolver, pide que reformulen la pregunta con sus palabras y señalen qué se pide.",
    "data": "Practica separar datos útiles de datos que sobran y pide que anoten las unidades de cada cantidad.",
    "strategy": "Pide que escriban cada operación y expliquen por qué la eligieron; apóyate en material concreto o dibujos.",
    "conclusion": "Pide cerrar cada respuesta con «Mi respuesta es… porque…» y comprobar el resultado con otra estrategia.",
}

STUDENT_TIP = {
    "understanding": "Antes de empezar, escribe con tus palabras qué te pide el reto.",
    "data": "Haz una lista con los datos que vas a usar y tacha los que no sirven.",
    "strategy": "Escribe cada operación que hagas y por qué la elegiste.",
    "conclusion": "Termina tu respuesta con «Mi respuesta es… porque…» y compruébala.",
}

RISK_ORDER = {"high": 0, "medium": 1, "no_data": 2, "none": 3}


def level(score: float | None) -> str:
    if score is None or pd.isna(score):
        return NO_DATA
    for name, minimum in reversed(list(zip(LEVELS, LEVEL_MINIMUMS))):
        if score >= minimum:
            return name
    return LEVELS[0]


def _r(value: float | None) -> float | None:
    if value is None or pd.isna(value):
        return None
    return round(float(value), 1)


# Loading --------------------------------------------------------------------
COLUMNS = ["student_id", "group_id", "subject", "period", "recorded_at", "delivered", *RUBRIC]


def load(
    db: Session,
    *,
    student_ids: Iterable[int] | None = None,
    group_ids: Iterable[int] | None = None,
) -> pd.DataFrame:
    stmt = select(*(getattr(ChallengeResult, c) for c in COLUMNS))
    if student_ids is not None:
        stmt = stmt.where(ChallengeResult.student_id.in_(list(student_ids)))
    if group_ids is not None:
        stmt = stmt.where(ChallengeResult.group_id.in_(list(group_ids)))
    return prepare(pd.DataFrame(db.execute(stmt).all(), columns=COLUMNS))


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize scores to 0-100 and order periods by their first date."""
    df = df.copy()
    df["delivered"] = df["delivered"].astype(bool)
    raw = df[list(RUBRIC)].apply(pd.to_numeric, errors="coerce")
    df["score"] = raw.sum(axis=1, min_count=len(RUBRIC)) / MAX_SCORE * 100
    for key, maximum in RUBRIC.items():
        df[key] = raw[key] / maximum * 100
    df.loc[~df["delivered"], [*RUBRIC, "score"]] = np.nan
    if len(df):
        first_date = df.groupby("period")["recorded_at"].transform("min")
        df["order"] = first_date.rank(method="dense").astype(int)
    else:
        df["order"] = pd.Series(dtype=int)
    return df


# Per-student metrics (vectorized) -------------------------------------------
def _student_periods(df: pd.DataFrame) -> pd.DataFrame:
    """One row per student and period: deliveries, mean score and skills."""
    return (
        df.groupby(["student_id", "order", "period"])
        .agg(
            assigned=("delivered", "size"),
            delivered=("delivered", "sum"),
            score=("score", "mean"),
            **{c: (c, "mean") for c in RUBRIC},
        )
        .reset_index()
        .sort_values(["student_id", "order"])
    )


def _slopes(table: pd.DataFrame, key: str, x: str, y: str) -> pd.Series:
    """Least-squares slope of ``y`` against ``x`` for each ``key`` (needs ≥ 2 points)."""
    t = table.dropna(subset=[y])
    xs, ys = t[x].astype(float), t[y].astype(float)
    grouped = pd.DataFrame({"k": t[key], "x": xs, "y": ys, "xx": xs * xs, "xy": xs * ys}).groupby("k")
    s = grouped.agg(n=("x", "size"), sx=("x", "sum"), sy=("y", "sum"), sxx=("xx", "sum"), sxy=("xy", "sum"))
    den = s["n"] * s["sxx"] - s["sx"] ** 2
    return ((s["n"] * s["sxy"] - s["sx"] * s["sy"]) / den).where((s["n"] >= 2) & (den != 0))


def _first_and_last(table: pd.DataFrame, keys: list[str], column: str) -> tuple[pd.Series, pd.Series]:
    grouped = table.dropna(subset=[column]).groupby(keys)[column]
    return grouped.first(), grouped.last()


def _period_point(period: str, score, delivered, assigned) -> dict:
    return {
        "period": period,
        "score": _r(score),
        "participation": _r(delivered / assigned * 100) if assigned else 0.0,
        "delivered": int(delivered),
        "assigned": int(assigned),
    }


def metrics(df: pd.DataFrame) -> dict[int, dict]:
    """Compute, in one pass, the metrics of every student present in ``df``."""
    if df.empty:
        return {}
    sp = _student_periods(df)
    trend = _slopes(sp, "student_id", "order", "score")
    _, score = _first_and_last(sp, ["student_id"], "score")
    skills = {c: _first_and_last(sp, ["student_id"], c) for c in RUBRIC}
    by_subject = (
        df.groupby(["student_id", "subject", "order"])["score"].mean().reset_index().sort_values("order")
    )
    subject_first, subject_last = _first_and_last(by_subject, ["student_id", "subject"], "score")
    subjects_of = by_subject.groupby("student_id")["subject"].unique()

    result = {}
    for student_id, rows in sp.groupby("student_id"):
        result[int(student_id)] = {
            "score": _r(score.get(student_id)),
            "trend": _r(trend.get(student_id)),
            "periods": [_period_point(r.period, r.score, r.delivered, r.assigned) for r in rows.itertuples()],
            "skills": [
                {"key": c, "name": SKILLS[c],
                 "current": _r(skills[c][1].get(student_id)), "initial": _r(skills[c][0].get(student_id))}
                for c in RUBRIC
            ],
            "subjects": sorted(
                (
                    {"key": s, "name": s, "current": _r(subject_last.get((student_id, s))),
                     "initial": _r(subject_first.get((student_id, s)))}
                    for s in subjects_of[student_id]
                ),
                key=lambda x: x["name"],
            ),
        }
    return result


EMPTY = {"score": None, "trend": None, "periods": [], "skills": [], "subjects": []}


def _extremes(indicators: list[dict]) -> tuple[dict | None, dict | None]:
    with_data = [i for i in indicators if i["current"] is not None]
    if not with_data:
        return None, None
    return max(with_data, key=lambda i: i["current"]), min(with_data, key=lambda i: i["current"])


def _alerts(m: dict) -> list[dict]:
    score, trend = m["score"], m["trend"]
    latest = m["periods"][-1] if m["periods"] else None
    if latest is None or score is None:
        return [{"type": "no_data", "message": "Todavía no hay entregas evaluadas."}]
    alerts = []
    if level(score) == LEVELS[0]:
        alerts.append({"type": "low_level", "message": f"Nivel bajo en el periodo más reciente ({score:.0f}/100)."})
    if trend is not None and trend <= DECLINE_THRESHOLD:
        alerts.append({"type": "decline", "message": f"El puntaje baja {abs(trend):.0f} puntos por periodo."})
    if latest["participation"] < MIN_PARTICIPATION:
        alerts.append({
            "type": "participation",
            "message": f"Entregó {latest['delivered']} de {latest['assigned']} retos en {latest['period']}.",
        })
    low = [x["name"] for x in m["subjects"] if x["current"] is not None and x["current"] < LOW_SUBJECT_SCORE]
    if low:
        names = low[0] if len(low) == 1 else ", ".join(low[:-1]) + f" y {low[-1]}"
        alerts.append({"type": "subject", "message": f"Puntaje bajo en {names}."})
    return alerts


def _risk(alerts: list[dict]) -> str:
    types = {a["type"] for a in alerts}
    if "no_data" in types:
        return "no_data"
    if len(alerts) >= 2 or {"low_level", "decline"} <= types:
        return "high"
    return "medium" if alerts else "none"


# Individual profile -----------------------------------------------------------
def student_profile(df: pd.DataFrame, student: Usuario, group: str | None, *, for_student: bool) -> dict:
    """Full profile of a student. ``for_student`` switches the tone of the advice."""
    m = metrics(df[df["student_id"] == student.id]).get(student.id, EMPTY)
    strength, focus = _extremes(m["skills"])
    _, weak_subject = _extremes(m["subjects"])
    alerts = _alerts(m)
    latest = m["periods"][-1] if m["periods"] else None
    trend = m["trend"]

    recommendations: list[str] = []
    goals: list[str] = []
    if focus:
        recommendations.append((STUDENT_TIP if for_student else TEACHER_STRATEGY)[focus["key"]])
        target = min(100, int(np.ceil((focus["current"] + 10) / 5) * 5))
        goals.append(f"Subir «{focus['name']}» de {focus['current']:.0f} a {target} en el próximo periodo.")
    if weak_subject:
        recommendations.append(
            f"Practica con un reto extra de {weak_subject['name']}."
            if for_student
            else f"Asigna práctica adicional de {weak_subject['name']}, su materia con menor puntaje "
                 f"({weak_subject['current']:.0f})."
        )
    if latest and latest["delivered"] < latest["assigned"]:
        missing = latest["assigned"] - latest["delivered"]
        recommendations.append(
            f"Te faltan {missing} retos por entregar en {latest['period']}. ¡Tú puedes!"
            if for_student
            else f"Revisa con el alumno (y su familia si hace falta) los {missing} retos sin entregar de {latest['period']}."
        )
        goals.append(f"Entregar todos los retos de {latest['period']}.")
    if for_student and trend is not None and trend > 0:
        recommendations.append(f"¡Vas mejorando! Subes {trend:.0f} puntos por periodo.")

    return {
        "student_id": student.id,
        "name": student.nombre_completo,
        "group": group,
        "score": m["score"],
        "level": level(m["score"]),
        "participation": latest["participation"] if latest else 0.0,
        "trend": trend,
        "risk": _risk(alerts),
        "periods": m["periods"],
        "subjects": m["subjects"],
        "skills": m["skills"],
        "strength": strength,
        "focus_area": focus,
        "focus_subject": weak_subject["name"] if weak_subject else None,
        "alerts": alerts,
        "recommendations": recommendations,
        "goals": goals,
    }


# Aggregates (group, teacher, school) -------------------------------------------
def _active_students(group: Grupo) -> list[Usuario]:
    return sorted((a for a in group.alumnos if a.activo), key=lambda a: a.nombre_completo)


def _student_rows(df: pd.DataFrame, group: Grupo) -> list[dict]:
    everyone = metrics(df)
    rows = []
    for student in _active_students(group):
        m = everyone.get(student.id, EMPTY)
        _, focus = _extremes(m["skills"])
        alerts = _alerts(m)
        rows.append({
            "student_id": student.id,
            "name": student.nombre_completo,
            "group_id": group.id,
            "group": group.nombre,
            "score": m["score"],
            "level": level(m["score"]),
            "participation": m["periods"][-1]["participation"] if m["periods"] else 0.0,
            "trend": m["trend"],
            "risk": _risk(alerts),
            "focus_area": focus["name"] if focus else None,
            "alerts": alerts,
        })
    return rows


def _by_priority(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (RISK_ORDER[r["risk"]], r["score"] if r["score"] is not None else -1))


def _aggregate_indicators(df: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """Skills and subjects of a set: mean of the first and latest period with data."""
    if df.empty:
        return [], []
    by_order = df.groupby("order")[[*RUBRIC, "score"]].mean()
    skills = []
    for c in RUBRIC:
        s = by_order[c].dropna()
        skills.append({"key": c, "name": SKILLS[c],
                       "current": _r(s.iloc[-1]) if len(s) else None,
                       "initial": _r(s.iloc[0]) if len(s) else None})
    by_subject = df.groupby(["subject", "order"])["score"].mean().reset_index().sort_values("order")
    first, last = _first_and_last(by_subject, ["subject"], "score")
    subjects = [{"key": s, "name": s, "current": _r(last.get(s)), "initial": _r(first.get(s))}
                for s in sorted(df["subject"].unique())]
    return skills, subjects


def _overview(df: pd.DataFrame, rows: list[dict], title: str) -> dict:
    periods = []
    if not df.empty:
        g = (
            _student_periods(df).groupby(["order", "period"])
            .agg(score=("score", "mean"), delivered=("delivered", "sum"), assigned=("assigned", "sum"))
            .reset_index().sort_values("order")
        )
        periods = [_period_point(r.period, r.score, r.delivered, r.assigned) for r in g.itertuples()]
    scores = [r["score"] for r in rows if r["score"] is not None]
    score = _r(np.mean(scores)) if scores else None
    series = pd.DataFrame({"k": 0, "x": range(len(periods)), "y": [p["score"] for p in periods]})
    trend = _slopes(series, "k", "x", "y").get(0) if periods else None
    skills, subjects = _aggregate_indicators(df)
    _, focus = _extremes(skills)
    distribution = {n: 0 for n in (*LEVELS, NO_DATA)}
    for r in rows:
        distribution[r["level"]] += 1
    return {
        "title": title,
        "students": len(rows),
        "score": score,
        "level": level(score),
        "participation": periods[-1]["participation"] if periods else 0.0,
        "trend": _r(trend),
        "at_risk": sum(r["risk"] == "high" for r in rows),
        "level_distribution": distribution,
        "periods": periods,
        "subjects": subjects,
        "skills": skills,
        "strategy": (
            f"Habilidad más débil: {focus['name'].lower()} ({focus['current']:.0f}/100). "
            + TEACHER_STRATEGY[focus["key"]]
        ) if focus else None,
        "note": NOTE,
    }


def _group_summary(group: Grupo, overview: dict) -> dict:
    return {
        "group_id": group.id,
        "name": group.nombre,
        "grade": group.grado,
        "teacher": group.docente.nombre_completo if group.docente else None,
        "students": overview["students"],
        "score": overview["score"],
        "level": overview["level"],
        "participation": overview["participation"],
        "trend": overview["trend"],
        "at_risk": overview["at_risk"],
    }


def group_dashboard(db: Session, group: Grupo) -> dict:
    df = load(db, group_ids=[group.id])
    rows = _student_rows(df, group)
    overview = _overview(df, rows, group.nombre)
    return {**overview, "group": _group_summary(group, overview), "rows": _by_priority(rows)}


def school_dashboard(db: Session, groups: list[Grupo], title: str, priority_limit: int = 10) -> dict:
    """Aggregate of several groups (teacher: own groups; director: whole plantel)."""
    df = load(db, group_ids=[g.id for g in groups])
    all_rows: list[dict] = []
    summaries = []
    for group in sorted(groups, key=lambda g: (g.grado or "", g.nombre)):
        sub = df[df["group_id"] == group.id]
        rows = _student_rows(sub, group)
        summaries.append(_group_summary(group, _overview(sub, rows, group.nombre)))
        all_rows.extend(rows)
    overview = _overview(df, all_rows, title)
    urgent = [r for r in _by_priority(all_rows) if r["risk"] == "high"]
    return {**overview, "groups": summaries, "priority": urgent[:priority_limit]}


def ranking(df: pd.DataFrame, students: list[Usuario], me: int, subject: str | None) -> list[dict]:
    """Group positions by current score. Only the requesting student's name is shown."""
    everyone = metrics(df)
    rows = []
    for s in students:
        m = everyone.get(s.id, EMPTY)
        if subject:
            value = next((x["current"] for x in m["subjects"] if x["name"] == subject), None)
        else:
            value = m["score"]
        if value is None:
            continue
        initials = ". ".join(part[0] for part in s.nombre_completo.split()[:2]) + "."
        rows.append({"name": s.nombre_completo if s.id == me else initials, "points": value, "me": s.id == me})
    rows.sort(key=lambda r: -r["points"])
    for r in rows:  # ties share the position
        r["position"] = 1 + sum(o["points"] > r["points"] for o in rows)
    return rows
