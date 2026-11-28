"""Educational-level analysis built from recorded challenge results.

Everything is computed with explicit rules over rubric-evaluated deliveries
(understanding, data, strategy, conclusion). No socioeconomic data is used and
the AI never decides levels: alerts and recommendations are explainable hints
for teachers, students and school leadership. User-facing text is Spanish.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable
from typing import Any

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
    if score is None:
        return NO_DATA
    for name, minimum in reversed(list(zip(LEVELS, LEVEL_MINIMUMS))):
        if score >= minimum:
            return name
    return LEVELS[0]


def _r(value: float | None) -> float | None:
    return None if value is None else round(float(value), 1) + 0.0  # no "-0.0"


def _mean(values: Iterable[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None


def _groups(rows: Iterable[dict], key: Callable[[dict], Any]) -> dict[Any, list[dict]]:
    """Group rows by ``key`` keeping their order; groups come out sorted by key."""
    grouped: dict[Any, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[key(row)].append(row)
    return dict(sorted(grouped.items()))


# Loading --------------------------------------------------------------------
COLUMNS = ["student_id", "group_id", "subject", "period", "recorded_at", "delivered", *RUBRIC]
Rows = list[dict]


def load(
    db: Session,
    *,
    student_ids: Iterable[int] | None = None,
    group_ids: Iterable[int] | None = None,
) -> Rows:
    stmt = select(*(getattr(ChallengeResult, c) for c in COLUMNS))
    if student_ids is not None:
        stmt = stmt.where(ChallengeResult.student_id.in_(list(student_ids)))
    if group_ids is not None:
        stmt = stmt.where(ChallengeResult.group_id.in_(list(group_ids)))
    return prepare(dict(zip(COLUMNS, row)) for row in db.execute(stmt).all())


def prepare(records: Iterable[dict]) -> Rows:
    """Normalize scores to 0-100 and order periods by their first date.

    Plain dicts on purpose: pandas/numpy cost ~65 MB of RAM for a few thousand rows.
    """
    rows = [dict(record) for record in records]
    first_date: dict[str, Any] = {}
    for row in rows:
        row["delivered"] = bool(row["delivered"])
        raw = {key: row.get(key) for key in RUBRIC}
        complete = row["delivered"] and all(value is not None for value in raw.values())
        row["score"] = sum(raw.values()) / MAX_SCORE * 100 if complete else None
        for key, maximum in RUBRIC.items():
            value = raw[key]
            row[key] = value / maximum * 100 if row["delivered"] and value is not None else None
        period = row["period"]
        if period not in first_date or row["recorded_at"] < first_date[period]:
            first_date[period] = row["recorded_at"]
    rank = {date: index + 1 for index, date in enumerate(sorted(set(first_date.values())))}
    for row in rows:
        row["order"] = rank[first_date[row["period"]]]
    return rows


# Per-student metrics ----------------------------------------------------------
def _student_periods(rows: Rows) -> Rows:
    """One row per student and period: deliveries, mean score and skills."""
    grouped = _groups(rows, lambda r: (r["student_id"], r["order"], r["period"]))
    return [
        {
            "student_id": student_id, "order": order, "period": period,
            "assigned": len(items),
            "delivered": sum(r["delivered"] for r in items),
            "score": _mean(r["score"] for r in items),
            **{c: _mean(r[c] for r in items) for c in RUBRIC},
        }
        for (student_id, order, period), items in grouped.items()
    ]


def _slope(points: Iterable[tuple[float, float | None]]) -> float | None:
    """Least-squares slope of ``y`` against ``x`` (needs ≥ 2 points with data)."""
    pts = [(float(x), float(y)) for x, y in points if y is not None]
    n = len(pts)
    sx, sy = sum(x for x, _ in pts), sum(y for _, y in pts)
    den = n * sum(x * x for x, _ in pts) - sx**2
    if n < 2 or den == 0:
        return None
    return (n * sum(x * y for x, y in pts) - sx * sy) / den


def _first_and_last(values: Iterable[float | None]) -> tuple[float | None, float | None]:
    present = [v for v in values if v is not None]
    return (present[0], present[-1]) if present else (None, None)


def _subject_indicators(rows: Rows) -> list[dict]:
    """Per subject: mean score of its first and latest period with data."""
    indicators = []
    for subject, items in _groups(rows, lambda r: r["subject"]).items():
        by_order = [_mean(r["score"] for r in group) for group in _groups(items, lambda r: r["order"]).values()]
        first, last = _first_and_last(by_order)
        indicators.append({"key": subject, "name": subject, "current": _r(last), "initial": _r(first)})
    return indicators


def _period_point(period: str, score, delivered, assigned) -> dict:
    return {
        "period": period,
        "score": _r(score),
        "participation": _r(delivered / assigned * 100) if assigned else 0.0,
        "delivered": int(delivered),
        "assigned": int(assigned),
    }


def metrics(rows: Rows) -> dict[int, dict]:
    """Compute, in one pass, the metrics of every student present in ``rows``."""
    by_student = _groups(rows, lambda r: r["student_id"])
    result = {}
    for student_id, periods in _groups(_student_periods(rows), lambda r: r["student_id"]).items():
        skills = []
        for c in RUBRIC:
            first, last = _first_and_last(p[c] for p in periods)
            skills.append({"key": c, "name": SKILLS[c], "current": _r(last), "initial": _r(first)})
        result[int(student_id)] = {
            "score": _r(_first_and_last(p["score"] for p in periods)[1]),
            "trend": _r(_slope((p["order"], p["score"]) for p in periods)),
            "periods": [_period_point(p["period"], p["score"], p["delivered"], p["assigned"]) for p in periods],
            "skills": skills,
            "subjects": _subject_indicators(by_student[student_id]),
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
def student_profile(df: Rows, student: Usuario, group: str | None, *, for_student: bool) -> dict:
    """Full profile of a student. ``for_student`` switches the tone of the advice."""
    m = metrics([r for r in df if r["student_id"] == student.id]).get(student.id, EMPTY)
    strength, focus = _extremes(m["skills"])
    _, weak_subject = _extremes(m["subjects"])
    alerts = _alerts(m)
    latest = m["periods"][-1] if m["periods"] else None
    trend = m["trend"]

    recommendations: list[str] = []
    goals: list[str] = []
    if focus:
        recommendations.append((STUDENT_TIP if for_student else TEACHER_STRATEGY)[focus["key"]])
        target = min(100, math.ceil((focus["current"] + 10) / 5) * 5)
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


def _student_rows(df: Rows, group: Grupo) -> list[dict]:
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


def _aggregate_indicators(rows: Rows) -> tuple[list[dict], list[dict]]:
    """Skills and subjects of a set: mean of the first and latest period with data."""
    if not rows:
        return [], []
    by_order = list(_groups(rows, lambda r: r["order"]).values())
    skills = []
    for c in RUBRIC:
        first, last = _first_and_last(_mean(r[c] for r in group) for group in by_order)
        skills.append({"key": c, "name": SKILLS[c], "current": _r(last), "initial": _r(first)})
    return skills, _subject_indicators(rows)


def _overview(df: Rows, rows: list[dict], title: str) -> dict:
    periods = [
        _period_point(
            period,
            _mean(p["score"] for p in items),
            sum(p["delivered"] for p in items),
            sum(p["assigned"] for p in items),
        )
        for (_, period), items in _groups(_student_periods(df), lambda p: (p["order"], p["period"])).items()
    ]
    score = _r(_mean(r["score"] for r in rows))
    trend = _slope((index, p["score"]) for index, p in enumerate(periods))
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
        sub = [r for r in df if r["group_id"] == group.id]
        rows = _student_rows(sub, group)
        summaries.append(_group_summary(group, _overview(sub, rows, group.nombre)))
        all_rows.extend(rows)
    overview = _overview(df, all_rows, title)
    urgent = [r for r in _by_priority(all_rows) if r["risk"] == "high"]
    return {**overview, "groups": summaries, "priority": urgent[:priority_limit]}


def ranking(df: Rows, students: list[Usuario], me: int, subject: str | None) -> list[dict]:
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
