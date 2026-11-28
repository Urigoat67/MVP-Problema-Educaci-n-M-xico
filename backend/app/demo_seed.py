"""Demo school content: 12 groups, rosters, challenge bank and three periods of results.

Deterministic (fixed random seed) and idempotent: it only creates what is
missing and generates results only when the table is empty.
"""

import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import demo_content as demo
from app.catalog import RUBRIC, SUBJECTS
from app.models import AlumnoGrupo, Challenge, ChallengeResult, Grupo, Lesson, Plantel, Rol, Usuario

PERIODS = [
    ("Diagnóstico inicial", datetime(2026, 9, 1, tzinfo=timezone.utc)),
    ("Corte 1", datetime(2026, 10, 13, tzinfo=timezone.utc)),
    ("Corte 2", datetime(2026, 11, 17, tzinfo=timezone.utc)),
]


def _user(db: Session, plantel: Plantel, username: str, name: str, role: Rol, password_hash: str) -> Usuario:
    user = db.scalar(select(Usuario).where(Usuario.username == username))
    if user:
        return user
    user = Usuario(plantel_id=plantel.id, nombre_completo=name, username=username,
                   rol=role.value, password_hash=password_hash)
    db.add(user)
    db.flush()
    return user


def _enroll(db: Session, student: Usuario, group: Grupo) -> None:
    exists = db.scalar(
        select(AlumnoGrupo.id).where(AlumnoGrupo.alumno_id == student.id, AlumnoGrupo.grupo_id == group.id)
    )
    if exists is None:
        db.add(AlumnoGrupo(alumno_id=student.id, grupo_id=group.id))


def _roster(key: str, index: int) -> list[str]:
    base = demo.ROSTERS.get(key, [])
    last_name = demo.LAST_NAMES[index % len(demo.LAST_NAMES)]
    extra = [f"{n} {last_name}" for n in demo.FIRST_NAMES if f"{n} {last_name}" not in base]
    return [*base, *extra]


def _challenges(db: Session) -> dict[str, list[Challenge]]:
    """Create the challenge bank; return the past challenges per subject, in order."""
    existing = {c.slug: c for c in db.scalars(select(Challenge)).all()}

    def get_or_create(slug: str, **fields) -> Challenge:
        if slug not in existing:
            existing[slug] = Challenge(slug=slug, **fields)
            db.add(existing[slug])
        return existing[slug]

    for c in demo.CURRENT_CHALLENGES:
        get_or_create(c["slug"], title=c["title"], subjects=c["subjects"], reading=c.get("reading"),
                      prompt=c["prompt"], examples=c.get("examples", []))
    past = {
        subject: [
            get_or_create(f"{subject[:3].lower()}-{i + 1:02d}", title=title, subjects=[subject],
                          prompt=prompt, examples=[])
            for i, (title, prompt) in enumerate(items)
        ]
        for subject, items in demo.PAST_CHALLENGES.items()
    }
    db.flush()
    return past


def _latent_profile(rng: random.Random, is_demo: bool) -> dict:
    """Hidden parameters used to simulate each student's results."""
    profile = {
        "ability": min(0.9, max(0.32, rng.gauss(0.58, 0.13))),
        "growth": rng.gauss(0.035, 0.04),
        "consistency": rng.uniform(0.6, 1.0),
        "skills": {c: rng.gauss(0, 0.07) for c in RUBRIC},
        "subjects": {s: rng.gauss(0, 0.06) for s in SUBJECTS},
    }
    if is_demo:  # strong in maths, struggles to justify conclusions
        profile.update(
            ability=0.62, growth=0.05, consistency=0.95,
            skills={"understanding": 0.08, "data": 0.05, "strategy": 0.12, "conclusion": -0.16},
            subjects={"Matemáticas": 0.15, "Ciencias": -0.06, "Lengua": 0.0},
        )
    return profile


def _results(
    db: Session,
    enrolments: list[tuple[Usuario, Grupo]],
    past: dict[str, list[Challenge]],
    recorder_id: int,
    demo_student_id: int,
) -> None:
    rng = random.Random(2026)
    rows = []
    for student, group in enrolments:
        p = _latent_profile(rng, student.id == demo_student_id)
        for order, (period, start) in enumerate(PERIODS):
            for subject, items in past.items():
                for challenge in items[order * 2: order * 2 + 2]:
                    delivered = rng.random() < min(1.0, p["consistency"] + 0.03 * order)
                    scores = {}
                    if delivered:
                        for key, maximum in RUBRIC.items():
                            chance = (p["ability"] + p["growth"] * order + p["skills"][key]
                                      + p["subjects"][subject] + rng.gauss(0, 0.08))
                            scores[key] = max(0, min(maximum, round(chance * maximum)))
                    rows.append(ChallengeResult(
                        student_id=student.id, group_id=group.id, challenge_id=challenge.id,
                        challenge_title=challenge.title, subject=subject, period=period,
                        recorded_at=start + timedelta(days=rng.randint(0, 20)), delivered=delivered,
                        source="teacher", recorded_by=recorder_id, **scores,
                    ))
    db.add_all(rows)


def seed_demo_school(db: Session, plantel: Plantel, demo_student: Usuario, password_hash: str) -> None:
    teachers = {u: _user(db, plantel, u, n, Rol.DOCENTE, password_hash) for u, n in demo.TEACHERS.items()}
    past = _challenges(db)
    enrolments: list[tuple[Usuario, Grupo]] = []
    for index, (grade, section, teacher, subject, schedule) in enumerate(demo.GROUPS):
        name = f"{grade}° {section}"
        group = db.scalar(select(Grupo).where(Grupo.plantel_id == plantel.id, Grupo.nombre == name))
        if not group:
            group = Grupo(plantel_id=plantel.id, docente_id=teachers[teacher].id, nombre=name, grado=f"{grade}°")
            db.add(group)
        group.subject = group.subject or subject
        group.schedule = group.schedule or schedule
        db.flush()
        if not db.scalar(select(Lesson.id).where(Lesson.group_id == group.id).limit(1)):
            db.add_all(
                Lesson(group_id=group.id, title=title, topic=topic, created_by=group.docente_id)
                for title, topic in demo.LESSONS.get(group.subject, [])
            )
        key = f"{grade}{section}"
        members = [demo_student] if key == demo.DEMO_STUDENT_GROUP else []
        names = _roster(key, index)[: demo.STUDENTS_PER_GROUP - len(members)]
        for n, full_name in enumerate(names, start=1):
            members.append(
                _user(db, plantel, f"alumno.{key.lower()}.{n:02d}", full_name, Rol.ALUMNO, password_hash)
            )
        for student in members:
            _enroll(db, student, group)
            enrolments.append((student, group))

    if not db.scalar(select(func.count(ChallengeResult.id))):
        _results(db, enrolments, past, teachers["docente.demo"].id, demo_student.id)
