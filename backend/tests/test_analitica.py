import json
from datetime import datetime, timezone

import pandas as pd
import pytest

from app.catalogo import CRITERIOS
from app.db import get_db
from app.main import app
from app.models import Reto, Usuario
from app.services import analitica, evaluacion
from tests.utils import auth_headers, login

PASSWORD = "claveSegura1"


# Servicio --------------------------------------------------------------------
def _fila(alumno_id, periodo, mes, materia="Matemáticas", entregado=True, notas=(2, 2, 3, 3)):
    c, d, o, k = notas if entregado else (None,) * 4
    return {
        "alumno_id": alumno_id, "grupo_id": 1, "materia": materia, "periodo": periodo,
        "fecha": datetime(2026, mes, 1, tzinfo=timezone.utc), "entregado": entregado,
        "comprension": c, "datos": d, "operaciones": o, "conclusion": k,
    }


def _alumno(id_=1, nombre="Ana"):
    return Usuario(id=id_, nombre_completo=nombre, username=f"a{id_}", password_hash="x", rol="alumno")


@pytest.mark.parametrize(
    ("puntaje", "esperado"),
    [(None, "Sin datos"), (0, "Bajo"), (44.9, "Bajo"), (45, "Medio-bajo"), (60, "Medio"), (75, "Alto")],
)
def test_niveles(puntaje, esperado):
    assert analitica.nivel(puntaje) == esperado


def test_preparar_normaliza_y_ordena_periodos():
    df = analitica.preparar(pd.DataFrame([
        _fila(1, "Corte 1", 10, notas=(1, 1, 3, 0)),
        _fila(1, "Diagnóstico", 9),
        _fila(1, "Corte 1", 10, entregado=False),
    ]))
    assert df.loc[0, "puntaje"] == pytest.approx(50.0)
    assert df.loc[0, "comprension"] == pytest.approx(50.0)
    assert df.loc[0, "conclusion"] == pytest.approx(0.0)
    assert pd.isna(df.loc[2, "puntaje"])
    assert dict(zip(df["periodo"], df["orden"])) == {"Diagnóstico": 1, "Corte 1": 2}


def test_perfil_detecta_descenso_participacion_y_area_de_mejora():
    df = analitica.preparar(pd.DataFrame([
        _fila(1, "P1", 9, notas=(2, 2, 3, 2)),        # 90
        _fila(1, "P2", 10, notas=(2, 1, 2, 1)),       # 60
        _fila(1, "P3", 11, notas=(1, 1, 2, 0)),       # 40
        _fila(1, "P3", 11, entregado=False),
        _fila(1, "P3", 11, entregado=False),
        _fila(2, "P3", 11),                           # otro alumno: no debe contar
    ]))
    perfil = analitica.perfil_alumno(df, _alumno(), "6.º A", para_alumno=False)

    assert perfil["puntaje"] == 40.0
    assert perfil["nivel"] == "Bajo"
    assert perfil["tendencia"] == -25.0
    assert perfil["participacion"] == pytest.approx(33.3)
    assert [p["puntaje"] for p in perfil["periodos"]] == [90.0, 60.0, 40.0]
    assert {a["tipo"] for a in perfil["alertas"]} == {"nivel_bajo", "descenso", "participacion", "materia"}
    assert perfil["materia_a_reforzar"] == "Matemáticas"
    assert perfil["riesgo"] == "alto"
    assert perfil["area_de_mejora"]["clave"] == "conclusion"
    assert perfil["fortaleza"]["clave"] in {"comprension", "datos", "operaciones"}
    assert perfil["recomendaciones"][0] == analitica.ESTRATEGIA_DOCENTE["conclusion"]


def test_perfil_para_el_alumno_usa_consejos_y_metas():
    df = analitica.preparar(pd.DataFrame([
        _fila(1, "P1", 9, notas=(1, 1, 1, 1)),
        _fila(1, "P2", 10, notas=(2, 2, 2, 1)),
    ]))
    perfil = analitica.perfil_alumno(df, _alumno(), None, para_alumno=True)
    assert perfil["recomendaciones"][0] == analitica.CONSEJO_ALUMNO["conclusion"]
    assert any("Vas mejorando" in r for r in perfil["recomendaciones"])
    assert perfil["metas"] and "Conclusión" in perfil["metas"][0]
    assert perfil["riesgo"] == "ninguno"


def test_perfil_sin_resultados():
    df = analitica.preparar(pd.DataFrame(columns=analitica.COLUMNAS))
    perfil = analitica.perfil_alumno(df, _alumno(), None, para_alumno=True)
    assert perfil["nivel"] == "Sin datos"
    assert perfil["riesgo"] == "sin_datos"
    assert perfil["periodos"] == []


# API -------------------------------------------------------------------------
def _crear(client, token, ruta, payload):
    r = client.post(f"/api/v1/{ruta}", json=payload, headers=auth_headers(token))
    assert r.status_code == 201, r.text
    return r.json()


def _usuario(client, token, username, rol, plantel_id):
    return _crear(client, token, "users", {
        "nombre_completo": username.title(), "username": username,
        "password": PASSWORD, "rol": rol, "plantel_id": plantel_id,
    })


@pytest.fixture
def escuela(client):
    admin = login(client, "admin", "admin123")
    plantel = _crear(client, admin, "planteles", {"nombre": "Escuela Sol", "clave": "SOL001"})
    pid = plantel["id"]
    ids = {u: _usuario(client, admin, u, rol, pid)["id"] for u, rol in [
        ("director.sol", "director"), ("profe.a", "docente"), ("profe.b", "docente"),
        ("alumna.a", "alumno"), ("alumno.b", "alumno"),
    ]}
    grupo_a = _crear(client, admin, "grupos", {"nombre": "6.º A", "plantel_id": pid, "docente_id": ids["profe.a"]})
    grupo_b = _crear(client, admin, "grupos", {"nombre": "6.º B", "plantel_id": pid, "docente_id": ids["profe.b"]})
    _crear(client, admin, f"grupos/{grupo_a['id']}/alumnos/{ids['alumna.a']}", {})
    _crear(client, admin, f"grupos/{grupo_b['id']}/alumnos/{ids['alumno.b']}", {})
    tokens = {u: login(client, u, PASSWORD) for u in ids}
    return {"ids": ids, "tokens": tokens, "grupo_a": grupo_a["id"], "grupo_b": grupo_b["id"], "plantel": pid}


RETO = {"reto": "El reto del agua", "materia": "Matemáticas", "comprension": 2, "datos": 1,
        "operaciones": 2, "conclusion": 1}

EJEMPLO = {"comprension": "Qué pide", "datos": "Los datos", "operaciones": "La cuenta", "conclusion": "Mi respuesta"}


@pytest.fixture
def retos(client):
    db = next(app.dependency_overrides[get_db]())
    agua = Reto(slug="agua", titulo="El reto del agua", materias=["Matemáticas"], consigna="¿Cuánto se ahorra?",
                ejemplos=[{"propuesta": EJEMPLO, "evaluacion": {
                    "puntajes": {"comprension": 2, "datos": 2, "operaciones": 3, "conclusion": 1},
                    "observaciones": {k: "ok" for k in EJEMPLO}, "acierto": "Bien", "siguiente_paso": "Comprueba"}}])
    lectura = Reto(slug="lectura", titulo="Detectives", materias=["Lengua"], lectura="Había una vez…",
                   consigna="¿Qué pasó?", ejemplos=[])
    db.add_all([agua, lectura])
    db.commit()
    ids = {"agua": agua.id, "lectura": lectura.id}
    db.close()
    return ids


def test_alumno_evalua_y_ve_su_avance(client, escuela, retos):
    token = escuela["tokens"]["alumna.a"]
    r = client.post("/api/v1/evaluaciones", headers=auth_headers(token),
                    json={"reto_id": retos["agua"], "propuesta": EJEMPLO})
    assert r.status_code == 200, r.text
    assert r.json()["fuente"] == "demo" and r.json()["resultado_id"]

    r = client.get("/api/v1/analitica/alumnos/me", headers=auth_headers(token))
    assert r.status_code == 200, r.text
    perfil = r.json()
    assert perfil["puntaje"] == 80.0
    assert perfil["nivel"] == "Alto"
    assert perfil["grupo"] == "6.º A"
    assert perfil["retos_completados"] == [retos["agua"]]
    assert perfil["reto_sugerido"]["id"] == retos["lectura"]
    assert perfil["metas"]

    r = client.get("/api/v1/analitica/alumnos/me/clasificacion", headers=auth_headers(token))
    assert r.json() == [{"posicion": 1, "nombre": "Alumna.A", "puntos": 80.0, "yo": True}]


def test_evaluacion_sin_llm_y_con_llm(client, escuela, retos, monkeypatch):
    token = escuela["tokens"]["alumna.a"]
    nueva = {"reto_id": retos["agua"], "propuesta": {"comprension": "Otra idea"}}
    monkeypatch.setattr(evaluacion.settings, "llm_api_key", None)
    r = client.post("/api/v1/evaluaciones", json=nueva, headers=auth_headers(token))
    assert r.status_code == 503

    respuesta = {"puntajes": {"comprension": 1, "datos": 0, "operaciones": 1, "conclusion": 0},
                 "observaciones": {k: "obs" for k in EJEMPLO}, "acierto": "a", "siguiente_paso": "b"}

    class Falsa:
        status_code = 200

        def __init__(self, contenido):
            self._c = contenido

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(self._c)}}]}

    monkeypatch.setattr(evaluacion.settings, "llm_api_key", "clave")
    monkeypatch.setattr(evaluacion.httpx, "post", lambda *a, **k: Falsa(respuesta))
    r = client.post("/api/v1/evaluaciones", json=nueva, headers=auth_headers(token))
    assert r.status_code == 200 and r.json()["fuente"] == "ia"

    malo = {**respuesta, "puntajes": {**respuesta["puntajes"], "datos": 7}}
    monkeypatch.setattr(evaluacion.httpx, "post", lambda *a, **k: Falsa(malo))
    r = client.post("/api/v1/evaluaciones", json=nueva, headers=auth_headers(token))
    assert r.status_code == 502


def test_prompt_y_pista_salen_del_backend(client, escuela, retos):
    token = escuela["tokens"]["alumna.a"]
    r = client.post("/api/v1/evaluaciones/prompt", headers=auth_headers(token),
                    json={"reto_id": retos["lectura"], "propuesta": {"comprension": "x"}, "pregunta": "¿Voy bien?"})
    titulos = [s["titulo"] for s in r.json()]
    assert titulos == ["Objetivo", "Contexto del reto", "Mi propuesta", "Mi pregunta", "Respuesta esperada"]
    assert "Había una vez" in r.json()[1]["texto"]
    r = client.post("/api/v1/evaluaciones/pista", headers=auth_headers(token),
                    json={"propuesta": {"comprension": "x"}})
    assert r.json()["pista"] == CRITERIOS[1]["pista"]


def test_catalogo_y_retos_son_publicos(client, retos):
    r = client.get("/api/v1/catalogo")
    assert [c["clave"] for c in r.json()["criterios"]] == ["comprension", "datos", "operaciones", "conclusion"]
    assert r.json()["puntaje_maximo"] == 10
    r = client.get("/api/v1/retos", params={"materia": "Lengua"})
    assert [x["slug"] for x in r.json()] == ["lectura"]
    assert client.get("/api/v1/retos/agua").json()["ejemplos"][0]["propuesta"] == EJEMPLO
    assert client.get("/api/v1/retos/nada").status_code == 404


def test_lista_del_grupo_solo_para_su_docente(client, escuela):
    g = escuela["grupo_a"]
    r = client.get(f"/api/v1/grupos/{g}/alumnos", headers=auth_headers(escuela["tokens"]["profe.a"]))
    assert [a["nombre_completo"] for a in r.json()] == ["Alumna.A"]
    r = client.get(f"/api/v1/grupos/{g}/alumnos", headers=auth_headers(escuela["tokens"]["profe.b"]))
    assert r.status_code == 403
    r = client.get("/api/v1/grupos", params={"mios": True}, headers=auth_headers(escuela["tokens"]["profe.a"]))
    assert [(x["nombre"], x["total_alumnos"]) for x in r.json()] == [("6.º A", 1)]


def test_alumno_no_puede_ver_ni_registrar_puntajes(client, escuela):
    token = escuela["tokens"]["alumna.a"]
    otro = escuela["ids"]["alumno.b"]
    assert client.get(f"/api/v1/analitica/alumnos/{otro}", headers=auth_headers(token)).status_code == 403
    r = client.post("/api/v1/resultados", json={**RETO, "alumno_id": escuela["ids"]["alumna.a"],
                                                 "grupo_id": escuela["grupo_a"]}, headers=auth_headers(token))
    assert r.status_code == 403
    assert client.get("/api/v1/analitica/plantel", headers=auth_headers(token)).status_code == 403


def test_rubrica_incompleta_es_invalida(client, escuela):
    token = escuela["tokens"]["profe.a"]
    base = {**RETO, "alumno_id": escuela["ids"]["alumna.a"], "grupo_id": escuela["grupo_a"]}
    r = client.post("/api/v1/resultados", json={**base, "conclusion": None}, headers=auth_headers(token))
    assert r.status_code == 422
    r = client.post("/api/v1/resultados", json={**base, "operaciones": 9}, headers=auth_headers(token))
    assert r.status_code == 422
def test_docente_solo_ve_sus_grupos(client, escuela):
    token = escuela["tokens"]["profe.a"]
    alumna, ajeno = escuela["ids"]["alumna.a"], escuela["ids"]["alumno.b"]
    registro = {**RETO, "alumno_id": alumna, "grupo_id": escuela["grupo_a"]}
    r = client.post("/api/v1/resultados", json=registro, headers=auth_headers(token))
    assert r.status_code == 201 and r.json()["fuente"] == "docente"

    r = client.get(f"/api/v1/analitica/grupos/{escuela['grupo_a']}", headers=auth_headers(token))
    assert r.status_code == 200
    tablero = r.json()
    assert tablero["alumnos"] == 1 and tablero["filas"][0]["alumno_id"] == alumna

    assert client.get(f"/api/v1/analitica/grupos/{escuela['grupo_b']}", headers=auth_headers(token)).status_code == 403
    assert client.get(f"/api/v1/analitica/alumnos/{ajeno}", headers=auth_headers(token)).status_code == 403
    r = client.post("/api/v1/resultados", json={**RETO, "alumno_id": ajeno, "grupo_id": escuela["grupo_b"]},
                    headers=auth_headers(token))
    assert r.status_code == 403

    r = client.get("/api/v1/analitica/docente", headers=auth_headers(token))
    assert r.status_code == 200
    assert [g["nombre"] for g in r.json()["grupos"]] == ["6.º A"]


def test_director_ve_el_plantel_completo(client, escuela):
    profe = escuela["tokens"]["profe.b"]
    ajeno = escuela["ids"]["alumno.b"]
    client.post("/api/v1/resultados", headers=auth_headers(profe), json={
        **RETO, "alumno_id": ajeno, "grupo_id": escuela["grupo_b"],
        "comprension": 0, "datos": 0, "operaciones": 1, "conclusion": 0,
    })
    r = client.get("/api/v1/analitica/plantel", headers=auth_headers(escuela["tokens"]["director.sol"]))
    assert r.status_code == 200, r.text
    tablero = r.json()
    assert tablero["titulo"] == "Escuela Sol"
    assert tablero["alumnos"] == 2
    assert [g["nombre"] for g in tablero["grupos"]] == ["6.º A", "6.º B"]
    assert tablero["distribucion_niveles"]["Bajo"] == 1
    assert tablero["distribucion_niveles"]["Sin datos"] == 1
    assert tablero["estrategia"]
