"""Carga la demo en la base: Escuela Horizonte, 12 grupos, banco de retos y tres
periodos de resultados simulados.

Determinista (semilla fija) e idempotente: solo crea lo que falta y genera
resultados si la tabla está vacía.
"""

import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import datos_demo as demo
from app.config import settings
from app.db import SessionLocal
from app.models import AlumnoGrupo, Grupo, Materia, Plantel, Resultado, Reto, Rol, Usuario
from app.security import hash_password
from app.services.analitica import RUBRICA

DEMO_PASSWORD = "AulaDemo2026"

PERIODOS = [
    ("Diagnóstico inicial", datetime(2026, 9, 1, tzinfo=timezone.utc)),
    ("Corte 1", datetime(2026, 10, 13, tzinfo=timezone.utc)),
    ("Corte 2", datetime(2026, 11, 17, tzinfo=timezone.utc)),
]


def _get_or_create_plantel(db: Session) -> Plantel:
    plantel = db.scalar(select(Plantel).where(Plantel.clave == "DEMO001"))
    if plantel:
        return plantel
    plantel = Plantel(nombre="Escuela Horizonte", clave="DEMO001")
    db.add(plantel)
    db.flush()
    return plantel


def _get_or_create_user(
    db: Session, plantel: Plantel, username: str, nombre: str, rol: Rol, password_hash: str
) -> Usuario:
    user = db.scalar(select(Usuario).where(Usuario.username == username))
    if user:
        return user
    user = Usuario(
        plantel_id=plantel.id, nombre_completo=nombre, username=username,
        rol=rol.value, password_hash=password_hash,
    )
    db.add(user)
    db.flush()
    return user


def _vincular(db: Session, alumno: Usuario, grupo: Grupo) -> None:
    existe = db.scalar(
        select(AlumnoGrupo).where(AlumnoGrupo.alumno_id == alumno.id, AlumnoGrupo.grupo_id == grupo.id)
    )
    if not existe:
        db.add(AlumnoGrupo(alumno_id=alumno.id, grupo_id=grupo.id))


def _nombres_grupo(clave: str, indice: int) -> list[str]:
    base = demo.LISTAS.get(clave, [])
    apellido = demo.APELLIDOS[indice % len(demo.APELLIDOS)]
    extra = [f"{n} {apellido}" for n in demo.NOMBRES if f"{n} {apellido}" not in base]
    return [*base, *extra][: demo.ALUMNOS_POR_GRUPO]


def _retos(db: Session) -> dict[str, list[Reto]]:
    """Crea el banco de retos y devuelve los históricos por materia, en orden."""
    existentes = {r.slug: r for r in db.scalars(select(Reto)).all()}

    def crear(slug: str, **campos) -> Reto:
        if slug in existentes:
            return existentes[slug]
        reto = Reto(slug=slug, **campos)
        db.add(reto)
        return reto

    for r in demo.RETOS_VIGENTES:
        crear(r["slug"], titulo=r["titulo"], materias=r["materias"], lectura=r.get("lectura"),
              consigna=r["consigna"], ejemplos=r.get("ejemplos", []))
    historicos = {
        materia: [
            crear(f"{materia[:3].lower()}-{i + 1:02d}", titulo=titulo, materias=[materia],
                  consigna=consigna, ejemplos=[])
            for i, (titulo, consigna) in enumerate(lista)
        ]
        for materia, lista in demo.RETOS_HISTORICOS.items()
    }
    db.flush()
    return historicos


def _perfil_latente(rng: random.Random, nombre: str) -> dict:
    """Parámetros ocultos con los que se simulan los resultados de cada alumno."""
    perfil = {
        "habilidad": min(0.9, max(0.32, rng.gauss(0.58, 0.13))),
        "crecimiento": rng.gauss(0.035, 0.04),
        "constancia": rng.uniform(0.6, 1.0),
        "habilidades": {c: rng.gauss(0, 0.07) for c in RUBRICA},
        "materias": {m.value: rng.gauss(0, 0.06) for m in Materia},
    }
    if nombre == demo.ALUMNO_DEMO:  # fuerte en matemáticas, le cuesta concluir.
        perfil.update(
            habilidad=0.62, crecimiento=0.05, constancia=0.95,
            habilidades={"comprension": 0.08, "datos": 0.05, "operaciones": 0.12, "conclusion": -0.16},
            materias={"Matemáticas": 0.15, "Ciencias": -0.06, "Lengua": 0.0},
        )
    return perfil


def _generar_resultados(
    db: Session, inscripciones: list[tuple[Usuario, Grupo]], retos: dict[str, list[Reto]], registrador: int
) -> None:
    rng = random.Random(2026)
    filas = []
    for alumno, grupo in inscripciones:
        p = _perfil_latente(rng, alumno.nombre_completo)
        for orden, (periodo, inicio) in enumerate(PERIODOS):
            for materia, lista in retos.items():
                for reto in lista[orden * 2: orden * 2 + 2]:
                    entrega = rng.random() < min(1.0, p["constancia"] + 0.03 * orden)
                    puntajes = {}
                    if entrega:
                        for clave, maximo in RUBRICA.items():
                            prob = (p["habilidad"] + p["crecimiento"] * orden + p["habilidades"][clave]
                                    + p["materias"][materia] + rng.gauss(0, 0.08))
                            puntajes[clave] = max(0, min(maximo, round(prob * maximo)))
                    filas.append(Resultado(
                        alumno_id=alumno.id, grupo_id=grupo.id, reto_id=reto.id, reto=reto.titulo,
                        materia=materia, periodo=periodo, fecha=inicio + timedelta(days=rng.randint(0, 20)),
                        entregado=entrega, fuente="docente", registrado_por=registrador, **puntajes,
                    ))
    db.add_all(filas)


def seed() -> None:
    db = SessionLocal()
    try:
        if not db.scalar(select(Usuario).where(Usuario.username == settings.seed_admin_username)):
            db.add(Usuario(
                nombre_completo="Administrador del sistema",
                username=settings.seed_admin_username,
                rol=Rol.ADMIN.value,
                password_hash=hash_password(settings.seed_admin_password),
            ))

        demo_hash = hash_password(DEMO_PASSWORD)  # un solo hash: bcrypt es lento a propósito
        plantel = _get_or_create_plantel(db)
        _get_or_create_user(db, plantel, "director.demo", "Dirección de primaria", Rol.DIRECTOR, demo_hash)
        docentes = {
            u: _get_or_create_user(db, plantel, u, n, Rol.DOCENTE, demo_hash) for u, n in demo.DOCENTES.items()
        }
        alumno_demo = _get_or_create_user(db, plantel, "alumno.demo", demo.ALUMNO_DEMO, Rol.ALUMNO, demo_hash)
        retos = _retos(db)

        # Bases de la versión anterior tenían un grupo «5° A» con el alumno demo.
        legado = db.scalar(select(Grupo).where(Grupo.plantel_id == plantel.id, Grupo.nombre == "5° A"))
        if legado:
            legado.nombre, legado.grado = "5.º A", "5"
            db.query(AlumnoGrupo).filter(
                AlumnoGrupo.grupo_id == legado.id, AlumnoGrupo.alumno_id == alumno_demo.id
            ).delete()

        inscripciones: list[tuple[Usuario, Grupo]] = []
        for indice, (grado, seccion, docente, materia, horario) in enumerate(demo.GRUPOS):
            nombre_grupo = f"{grado}.º {seccion}"
            grupo = db.scalar(select(Grupo).where(Grupo.plantel_id == plantel.id, Grupo.nombre == nombre_grupo))
            if not grupo:
                grupo = Grupo(plantel_id=plantel.id, docente_id=docentes[docente].id,
                              nombre=nombre_grupo, grado=str(grado))
                db.add(grupo)
            grupo.materia = grupo.materia or materia
            grupo.horario = grupo.horario or horario
            db.flush()
            clave = f"{grado}{seccion}"
            for n, nombre in enumerate(_nombres_grupo(clave, indice), start=1):
                alumno = alumno_demo if nombre == demo.ALUMNO_DEMO else _get_or_create_user(
                    db, plantel, f"alumno.{clave.lower()}.{n:02d}", nombre, Rol.ALUMNO, demo_hash
                )
                _vincular(db, alumno, grupo)
                inscripciones.append((alumno, grupo))

        if not db.scalar(select(func.count(Resultado.id))):
            _generar_resultados(db, inscripciones, retos, docentes["docente.demo"].id)

        db.commit()
    finally:
        db.close()
