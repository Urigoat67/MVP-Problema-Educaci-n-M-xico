# Cascarón de Aula de Retos

Prototipo local de los portales de Dirección, Docente y Alumno. Usa Node.js 20.9 o superior. Desde esta carpeta ejecuta:

```bash
npm ci
npm run dev
```

Abre [http://localhost:3000](http://localhost:3000). Los accesos de ejemplo son `director.demo`, `docente.demo` y `alumno.demo`. La contraseña de los tres perfiles es `AulaDemo2026`.

1. En **Dirección → Gestión escolar**, registra un plan SEP con un fragmento de texto o asigna un docente a un grupo. Usa datos ficticios. El grupo 6.º A incluye a Sofía Méndez, la alumna de demo.
2. En **Docente → Banco de problemas**, registra una guía, crea un reto y publícalo para 6.º A. En **Evaluaciones del ciclo** puedes publicar el diagnóstico, los bimestres y el examen final.
3. En **Alumno**, abre la actividad desde **Mi tablero** o **Evaluaciones**, escribe el razonamiento y la solución, y agrega una foto o audio de prueba. En **Retos**, el ejercicio de frijoles incluye una respuesta precargada que se puede evaluar sin clave.
4. En **Docente → Desempeño**, abre la entrega publicada. En **Alumno → Mi avance**, consulta el historial por materia.

Usa el mismo navegador y la misma dirección para conservar los cambios entre perfiles. La demo guarda sus datos localmente en el navegador y registra los nombres y tipos de los archivos seleccionados. Los borradores se generan con una plantilla editable. Para evaluar respuestas nuevas, configura `OPENAI_API_KEY` en `.env.local`. La vista de reels requiere el backend local de la aplicación.
