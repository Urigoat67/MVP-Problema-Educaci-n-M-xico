"""Contenido ficticio de la demo: banco de retos, listas de alumnos y clases.

Vive en el backend y se carga en la base de datos con `app.seed`; el front
solo lo consulta por la API.
"""

# Ejemplos de propuestas con su evaluación ya resuelta (fuente «demo»).
_AGUA_EJEMPLOS = [
    {
        "propuesta": {
            "comprension": "Tenemos que ver cuánta agua ya no gastaría la escuela.",
            "datos": "Son mil litros en la semana y hay que quitar el veinte por ciento.",
            "operaciones": "Primero hice mil entre cien y me salió diez. Luego hice diez por veinte.",
            "conclusion": "Creo que salen doscientos litros, pero no puse cómo se revisa.",
        },
        "evaluacion": {
            "puntajes": {"comprension": 2, "datos": 2, "operaciones": 3, "conclusion": 1},
            "observaciones": {
                "comprension": "Identificaron qué cantidad necesitaban encontrar.",
                "datos": "Identificaron los mil litros y el veinte por ciento.",
                "operaciones": "Explicaron cómo pasaron del uno al veinte por ciento.",
                "conclusion": "Dieron el ahorro en litros. Falta comprobarlo.",
            },
            "acierto": "Mostraron cómo pasar del uno al veinte por ciento.",
            "siguiente_paso": "¿Cómo comprobarían su resultado separando los litros que se ahorran de los que quedan?",
        },
    },
    {
        "propuesta": {
            "comprension": "Hay que ver cuánta agua ahorramos.",
            "datos": "Vi que dice mil litros y veinte, pero no puse qué significa ese veinte.",
            "operaciones": "Hice mil menos veinte porque pensé que había que quitarle veinte litros.",
            "conclusion": "Me salió novecientos ochenta. Creo que eso es lo que queda, pero no sé si es el ahorro.",
        },
        "evaluacion": {
            "puntajes": {"comprension": 2, "datos": 1, "operaciones": 1, "conclusion": 1},
            "observaciones": {
                "comprension": "Identificaron qué cantidad necesitaban encontrar.",
                "datos": "Encontraron los números. Falta reconocer que veinte es un porcentaje.",
                "operaciones": "Restaron veinte litros. Prueben qué quiere decir veinte de cada cien antes de elegir la operación.",
                "conclusion": "Notaron que lo que queda y lo que se ahorra son dos cantidades distintas.",
            },
            "acierto": "Identificaron qué pregunta deben responder y dejaron escrita la operación que intentaron.",
            "siguiente_paso": "Piensen en grupos de cien litros. ¿Cuántos litros se ahorrarían en cada grupo?",
        },
    },
]

_SEMILLAS_EJEMPLOS = [
    {
        "propuesta": {
            "comprension": "Hay que repartir las semillas y escoger dónde poner las charolas.",
            "datos": "Dice que hay 24 semillas y cuatro charolas.",
            "operaciones": "Creo que van seis en cada una. Las fui pensando de seis en seis, pero no anoté la cuenta.",
            "conclusion": "Yo las pondría en la ventana porque ahí está más clarito. No sé bien qué tiene que ver eso con el frijol.",
        },
        "pregunta": "¿Qué me falta explicar de mi cálculo y de la luz que necesitan los frijoles?",
        "evaluacion": {
            "puntajes": {"comprension": 2, "datos": 2, "operaciones": 2, "conclusion": 1},
            "observaciones": {
                "comprension": "Identificaste las dos decisiones: repartir las semillas y elegir un lugar.",
                "datos": "Usaste las cantidades correctas. También puedes anotar qué dice el texto sobre la luz.",
                "operaciones": "Seis por charola es correcto. Escribe la operación que te dio ese número y verifica que usaste las 24 semillas.",
                "conclusion": "Elegiste la ventana. Explica por qué la luz ayuda a los frijoles después de que brotan.",
            },
            "acierto": "Encontraste las cantidades importantes y propusiste un reparto igual.",
            "siguiente_paso": "Multiplica tu cantidad por el número de charolas para comprobar el reparto. Después completa: «Elegí la ventana porque el texto dice que…».",
        },
    },
]

# Retos vigentes: los que el alumno y el docente pueden abrir en la demo.
RETOS_VIGENTES = [
    {
        "slug": "agua", "titulo": "El reto del agua", "materias": ["Matemáticas", "Ciencias"],
        "consigna": "La escuela usa 1,000 litros de agua por semana. Si reduce su consumo un 20 %, ¿cuántos litros ahorrará? Explica cómo lo sabes.",
        "ejemplos": _AGUA_EJEMPLOS,
    },
    {
        "slug": "pizza", "titulo": "Reparte la pizza", "materias": ["Matemáticas"],
        "consigna": "Cuatro amigos comparten dos pizzas en partes iguales. ¿Qué parte de una pizza le toca a cada uno?",
    },
    {
        "slug": "huerto", "titulo": "Un huerto para mi escuela", "materias": ["Ciencias", "Matemáticas"],
        "consigna": "Reparte doce plantas en tres cajas y explica dónde las pondrías para que reciban suficiente luz.",
    },
    {
        "slug": "historia", "titulo": "Detectives de historias", "materias": ["Lengua"],
        "consigna": "Mara dejó su paraguas en casa y volvió con la mochila empapada. ¿Qué ocurrió? Explica qué pistas usaste.",
    },
    {
        "slug": "semillas-huerto", "titulo": "¿Dónde crecerán los frijoles?",
        "materias": ["Lengua", "Ciencias", "Matemáticas"],
        "lectura": "En la Escuela Horizonte quieren plantar 24 semillas de frijol en el huerto. Tienen cuatro charolas y quieren poner la misma cantidad de semillas en cada una. Cerca de la ventana entra luz natural casi todo el día. En el armario hay espacio, pero está oscuro. La maestra les recordó que, después de brotar, las plantas necesitan luz para crecer.",
        "consigna": "¿Cuántas semillas pondrías en cada charola y en qué lugar las dejarías después de que broten? Explica tu cálculo y usa una pista del texto para justificar el lugar.",
        "ejemplos": _SEMILLAS_EJEMPLOS,
    },
]

# Retos ya trabajados en periodos anteriores (alimentan el historial). Dos por periodo y materia.
RETOS_HISTORICOS = {
    "Matemáticas": [
        ("Fracciones en la tiendita", "Un paquete de 12 galletas cuesta $36. ¿Cuánto cuestan 3 galletas? Explica tu estrategia."),
        ("Medimos el patio", "El patio mide 18 m de largo y 12 m de ancho. ¿Cuántos metros de cinta se necesitan para rodearlo?"),
        ("Gráfica de la cooperativa", "La cooperativa vendió 40 tortas el lunes, 25 el martes y 35 el miércoles. ¿Qué día vendió más y cuánto más que el día con menos ventas?"),
        ("El costo del paseo", "El autobús cuesta $4,500 y viajarán 30 alumnos. ¿Cuánto debe aportar cada uno?"),
        ("Ahorro para la feria", "Luis ahorra $15 cada semana. ¿En cuántas semanas juntará $120?"),
        ("Mosaicos del salón", "Un mural de 6 por 4 cuadros tiene un cuarto de los cuadros pintados de azul. ¿Cuántos cuadros son azules?"),
    ],
    "Ciencias": [
        ("El ciclo del agua", "Explica por qué se forman gotas en la parte de afuera de un vaso con agua fría."),
        ("¿Qué flota y qué se hunde?", "Predice si una manzana, una moneda y un corcho flotan en agua. Explica tu predicción."),
        ("Cuidemos la energía", "Propón dos acciones para reducir el uso de electricidad en tu salón y explica cómo medirías el ahorro."),
        ("Las sombras del día", "¿Por qué tu sombra es más corta al mediodía que en la mañana?"),
        ("Mezclas en la cocina", "¿Cómo separarías una mezcla de agua con arena? Describe los pasos."),
        ("El viaje de la semilla", "Describe dos formas en que las semillas pueden llegar lejos de la planta que las produjo."),
    ],
    "Lengua": [
        ("La carta al alcalde", "Escribe los argumentos principales de una carta para pedir un cruce peatonal frente a la escuela."),
        ("Instructivo de un juego", "Ordena los pasos para jugar a la lotería y explica por qué elegiste ese orden."),
        ("Noticias de mi colonia", "Lee un titular y escribe qué preguntas responderías en la noticia completa."),
        ("Leyendas de mi región", "Identifica el personaje principal, el lugar y el problema de una leyenda que conozcas."),
        ("El debate del recreo", "Da dos razones a favor y una en contra de ampliar el recreo diez minutos."),
        ("Poemas del barrio", "Encuentra dos palabras que rimen en un poema y explica qué imagen te provoca."),
    ],
}

DOCENTES = {
    "docente.demo": "Docente de primaria",
    "docente.ortiz": "Mtro. Ramón Ortiz",
    "docente.luna": "Mtra. Patricia Luna",
}

# (grado, sección, docente, materia, horario). Los del docente demo coinciden con la demo original.
GRUPOS = [
    (1, "A", "docente.ortiz", "Lengua", "08:00–08:45"),
    (1, "B", "docente.ortiz", "Matemáticas", "09:00–09:45"),
    (2, "A", "docente.ortiz", "Ciencias", "10:00–10:45"),
    (2, "B", "docente.ortiz", "Lengua", "11:00–11:45"),
    (3, "A", "docente.ortiz", "Matemáticas", "12:00–12:45"),
    (3, "B", "docente.luna", "Ciencias", "08:00–08:45"),
    (4, "A", "docente.demo", "Ciencias", "12:00–12:45"),
    (4, "B", "docente.luna", "Lengua", "09:00–09:45"),
    (5, "A", "docente.demo", "Matemáticas", "08:00–08:45"),
    (5, "B", "docente.demo", "Lengua", "09:00–09:45"),
    (6, "A", "docente.demo", "Matemáticas", "10:00–10:45"),
    (6, "B", "docente.demo", "Ciencias", "11:00–11:45"),
]

LISTAS = {
    "6A": ["Ana Torres", "Mariana Ruiz", "Sofía Méndez", "Mateo Cruz", "Diego Flores",
           "Luis García", "Valeria Pérez", "Camila Ríos"],
    "6B": ["Daniel Ríos", "Camila Soto", "Julia Mendoza", "Bruno León", "Lucía Reyes", "Emilio Rojas"],
}
NOMBRES = ["Alma", "Pablo", "Eva", "Joel", "Lola", "Inés", "Leo", "Nora", "Iván", "Elena", "Hugo",
           "Luz", "Mario", "Sara", "Alex", "Elsa", "Raúl", "Emma", "Nicolás", "Irene"]
APELLIDOS = ["Navarro", "Campos", "Medina", "Romero", "Salas", "Silva", "Ortiz", "Vega", "Mejía",
             "Mora", "Ibarra", "Paz"]
ALUMNOS_POR_GRUPO = 20
ALUMNO_DEMO = "Sofía Méndez"
