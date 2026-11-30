---
name: handoff
description: Escribe la nota de traspaso de una tarea en docs/handoffs/ para que la siguiente sesión (que no recuerda nada) pueda seguir. Úsala al terminar, abandonar o bloquearse en cualquier tarea, antes de abrir el PR.
---

# Nota de traspaso

1. Crea `docs/handoffs/AAAA-MM-DD-<rol>-<tema>.md` (fecha de hoy, rol en minúsculas:
   `research`, `data`, `modeling`, `critic`). Si ya existe, añade `-2`.
2. Copia la estructura de `docs/handoffs/_template.md` y rellénala:
   - **Estado** honesto: terminado, a medias o bloqueado.
   - **Qué hice**: hechos, con rutas de fichero. Sin narrar el proceso.
   - **Qué verifiqué**: solo lo comprobado con datos reales, con su línea en
     `docs/decisions.md`.
   - **Disponibilidad**: obligatoria si añadiste o usas variables nuevas.
   - **Qué queda / riesgos**: lo que no hiciste y lo que podría estar mal.
   - **Pido a otros**: cambios en ficheros que no son de tu rol, con el rol dueño.
   - **Cómo reproducir**: comandos exactos.
3. No edites notas de otros. No pegues datos ni secretos.
4. Enlaza la nota en el cuerpo del PR.
