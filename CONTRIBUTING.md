# Guía de contribución

## Roles del equipo
| Rol | Integrante |
|---|---|
| Product Owner | Raúl Rivera |
| Scrum Master | Angela Mancilla |
| Desarrollador principal | Héctor Beyer |
| Desarrollador secundario (coordinación de pruebas) | Luis Antivil |

En el sprint 3 el código lo desarrolló Héctor Beyer; Luis Antivil coordinó y ejecutó las pruebas. Todos los sprints son responsabilidad del equipo completo; cada integrante lidera las tareas de su rol.

## Flujo con Git (sprint 3)
- GitHub se usó para alojar el código y publicarlo en Vercel.
- `main`: producción. Vercel despliega cada cambio que se integra en esta rama.
- `pruebas`: Vercel publica una vista previa conectada a la base de datos y a la carpeta de archivos de pruebas.

## Meta para el sprint 4
- Ramas por historia, por ejemplo `hu-04-formulario-movil` o `fix-sync-duplicados`.
- Commits pequeños, en español y en imperativo: «Valida horómetro final mayor que inicial».
- Todo cambio entra por *pull request* con al menos una revisión de otro integrante.
- Pruebas automáticas en cada *pull request* con GitHub Actions.

## Lista de revisión antes de integrar un cambio
- [ ] Pasan `pytest core/tests` y `python manage.py test pruebas`.
- [ ] Las vistas obtienen equipos con `equipos_visibles` o `equipo_o_403`, nunca con `Equipo.objects` directo.
- [ ] Las acciones sensibles llaman a `auditoria.services.registrar`.
- [ ] No hay JavaScript en línea en las plantillas (la CSP lo bloquea); los datos entran al DOM con `textContent` o `COVEPA.el`.
- [ ] Los textos de pantalla están en español claro, con verbos de acción («Guardar mantención»).
- [ ] Si cambia un modelo: `makemigrations` y revisar el archivo generado.
- [ ] Ningún secreto en el repositorio (`.env` está en `.gitignore`).

## Estilo
`ruff check .` antes de subir. Nombres de dominio en español; código y comentarios en español.
