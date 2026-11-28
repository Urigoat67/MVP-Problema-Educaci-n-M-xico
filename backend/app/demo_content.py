"""Fictional demo content: challenge bank, class rosters and schedules.

Lives in the backend and is loaded into the database by ``app.seed``; the
frontend only reads it through the API.
"""

# Demo proposals with an already-solved evaluation (source "demo").
_WATER_EXAMPLES = [
    {
        "proposal": {
            "understanding": "Tenemos que ver cuánta agua ya no gastaría la escuela.",
            "data": "Son mil litros en la semana y hay que quitar el veinte por ciento.",
            "strategy": "Primero hice mil entre cien y me salió diez. Luego hice diez por veinte.",
            "conclusion": "Creo que salen doscientos litros, pero no puse cómo se revisa.",
        },
        "evaluation": {
            "scores": {"understanding": 2, "data": 2, "strategy": 3, "conclusion": 1},
            "observations": {
                "understanding": "Identificaron qué cantidad necesitaban encontrar.",
                "data": "Identificaron los mil litros y el veinte por ciento.",
                "strategy": "Explicaron cómo pasaron del uno al veinte por ciento.",
                "conclusion": "Dieron el ahorro en litros. Falta comprobarlo.",
            },
            "strength": "Mostraron cómo pasar del uno al veinte por ciento.",
            "next_step": "¿Cómo comprobarían su resultado separando los litros que se ahorran de los que quedan?",
        },
    },
    {
        "proposal": {
            "understanding": "Hay que ver cuánta agua ahorramos.",
            "data": "Vi que dice mil litros y veinte, pero no puse qué significa ese veinte.",
            "strategy": "Hice mil menos veinte porque pensé que había que quitarle veinte litros.",
            "conclusion": "Me salió novecientos ochenta. Creo que eso es lo que queda, pero no sé si es el ahorro.",
        },
        "evaluation": {
            "scores": {"understanding": 2, "data": 1, "strategy": 1, "conclusion": 1},
            "observations": {
                "understanding": "Identificaron qué cantidad necesitaban encontrar.",
                "data": "Encontraron los números. Falta reconocer que veinte es un porcentaje.",
                "strategy": "Restaron veinte litros. Prueben qué quiere decir veinte de cada cien antes de elegir la operación.",
                "conclusion": "Notaron que lo que queda y lo que se ahorra son dos cantidades distintas.",
            },
            "strength": "Identificaron qué pregunta deben responder y dejaron escrita la operación que intentaron.",
            "next_step": "Piensen en grupos de cien litros. ¿Cuántos litros se ahorrarían en cada grupo?",
        },
    },
]

_SEEDS_EXAMPLES = [
    {
        "proposal": {
            "understanding": "Hay que repartir las semillas y escoger dónde poner las charolas.",
            "data": "Dice que hay 24 semillas y cuatro charolas.",
            "strategy": "Creo que van seis en cada una. Las fui pensando de seis en seis, pero no anoté la cuenta.",
            "conclusion": "Yo las pondría en la ventana porque ahí está más clarito. No sé bien qué tiene que ver eso con el frijol.",
        },
        "question": "¿Qué me falta explicar de mi cálculo y de la luz que necesitan los frijoles?",
        "evaluation": {
            "scores": {"understanding": 2, "data": 2, "strategy": 2, "conclusion": 1},
            "observations": {
                "understanding": "Identificaste las dos decisiones: repartir las semillas y elegir un lugar.",
                "data": "Usaste las cantidades correctas. También puedes anotar qué dice el texto sobre la luz.",
                "strategy": "Seis por charola es correcto. Escribe la operación que te dio ese número y verifica que usaste las 24 semillas.",
                "conclusion": "Elegiste la ventana. Explica por qué la luz ayuda a los frijoles después de que brotan.",
            },
            "strength": "Encontraste las cantidades importantes y propusiste un reparto igual.",
            "next_step": "Multiplica tu cantidad por el número de charolas para comprobar el reparto. Después completa: «Elegí la ventana porque el texto dice que…».",
        },
    },
]

# Current challenges: the ones students and teachers open in the demo.
CURRENT_CHALLENGES = [
    {
        "slug": "agua", "title": "El reto del agua", "subjects": ["Matemáticas", "Ciencias"],
        "prompt": "La escuela usa 1,000 litros de agua por semana. Si reduce su consumo un 20 %, ¿cuántos litros ahorrará? Explica cómo lo sabes.",
        "examples": _WATER_EXAMPLES,
    },
    {
        "slug": "pizza", "title": "Reparte la pizza", "subjects": ["Matemáticas"],
        "prompt": "Cuatro amigos comparten dos pizzas en partes iguales. ¿Qué parte de una pizza le toca a cada uno?",
    },
    {
        "slug": "huerto", "title": "Un huerto para mi escuela", "subjects": ["Ciencias", "Matemáticas"],
        "prompt": "Reparte doce plantas en tres cajas y explica dónde las pondrías para que reciban suficiente luz.",
    },
    {
        "slug": "historia", "title": "Detectives de historias", "subjects": ["Lengua"],
        "prompt": "Mara dejó su paraguas en casa y volvió con la mochila empapada. ¿Qué ocurrió? Explica qué pistas usaste.",
    },
    {
        "slug": "semillas-huerto", "title": "¿Dónde crecerán los frijoles?",
        "subjects": ["Lengua", "Ciencias", "Matemáticas"],
        "reading": "En la Escuela Horizonte quieren plantar 24 semillas de frijol en el huerto. Tienen cuatro charolas y quieren poner la misma cantidad de semillas en cada una. Cerca de la ventana entra luz natural casi todo el día. En el armario hay espacio, pero está oscuro. La maestra les recordó que, después de brotar, las plantas necesitan luz para crecer.",
        "prompt": "¿Cuántas semillas pondrías en cada charola y en qué lugar las dejarías después de que broten? Explica tu cálculo y usa una pista del texto para justificar el lugar.",
        "examples": _SEEDS_EXAMPLES,
    },
]

# Challenges worked in previous periods (they feed the history). Two per period and subject.
PAST_CHALLENGES = {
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

TEACHERS = {
    "docente.demo": "Docente de primaria",
    "docente.ortiz": "Mtro. Ramón Ortiz",
    "docente.luna": "Mtra. Patricia Luna",
}

# (grade, section, teacher, subject, schedule). docente.demo keeps the original demo classes.
GROUPS = [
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

ROSTERS = {
    "6A": ["Ana Torres", "Mariana Ruiz", "Sofía Méndez", "Mateo Cruz", "Diego Flores",
           "Luis García", "Valeria Pérez", "Camila Ríos"],
    "6B": ["Daniel Ríos", "Camila Soto", "Julia Mendoza", "Bruno León", "Lucía Reyes", "Emilio Rojas"],
}
FIRST_NAMES = ["Alma", "Pablo", "Eva", "Joel", "Lola", "Inés", "Leo", "Nora", "Iván", "Elena", "Hugo",
           "Luz", "Mario", "Sara", "Alex", "Elsa", "Raúl", "Emma", "Nicolás", "Irene"]
LAST_NAMES = ["Navarro", "Campos", "Medina", "Romero", "Salas", "Silva", "Ortiz", "Vega", "Mejía",
             "Mora", "Ibarra", "Paz"]
STUDENTS_PER_GROUP = 20
# alumno.demo (created by app.seed) is enrolled here and gets a fixed profile.
DEMO_STUDENT_GROUP = "5A"


# Lessons per class subject: (title, topic for the illustrative video).
LESSONS = {
    "Matemáticas": [
        ("Fracciones equivalentes", "Qué son las fracciones equivalentes y cómo encontrarlas con dibujos"),
        ("Porcentajes en la vida diaria", "Cómo calcular un porcentaje con ejemplos de descuentos y ahorro"),
    ],
    "Ciencias": [
        ("El ciclo del agua", "Cómo el agua se evapora, se condensa y vuelve a caer como lluvia"),
        ("Las plantas y la luz", "Por qué las plantas necesitan luz para crecer: la fotosíntesis"),
    ],
    "Lengua": [
        ("Idea principal de un texto", "Cómo encontrar la idea principal de un texto paso a paso"),
        ("Argumentar con razones", "Cómo dar razones para defender una opinión"),
    ],
}
