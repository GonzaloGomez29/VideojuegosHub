# Diario del equipo — VideojuegosHub

**Asignatura:** Evolución y Gestión de la Configuración (EGC) — Curso 2026/2027  
**Responsable del seguimiento:** Javier Jiménez Galván (Project Manager)  
**Última actualización:** 11/12/2026

Este diario recoge cronológicamente los avances, acuerdos, incidencias y decisiones relevantes del proyecto. Las actas de reunión y las issues del repositorio complementan este registro y permiten consultar el detalle de cada actuación.

## 07/11/2026 — Organización inicial del equipo

Se celebró la primera reunión para organizar el proyecto, repartir la redacción de los apartados del acta fundacional y establecer una distribución inicial de roles y responsabilidades. De los cinco integrantes inicialmente previstos, uno no pudo continuar al no superar el examen e Israel no asistió a la reunión, por lo que quedó pendiente confirmar la composición definitiva del equipo.

**Referencia:** [Acta de reunión nº 01](reuniones/reunion-01.md).

## 09/11/2026 — Formalización del acta fundacional

Se firmó el acta fundacional inicial, en la que se recogieron los acuerdos de organización, comunicación, gestión de ramas, tareas, commits y CI/CD del equipo.

Durante la fase inicial del proyecto, el tutor aprobó la propuesta de VideojuegosHub: adaptar UVLHub al dominio de los videojuegos mediante datasets en formato CSV. No se dispone de la fecha exacta de dicha aprobación.

## 13/11/2026 — Reorganización del equipo y creación del repositorio

Ante la falta de confirmación de la participación de Israel, se decidió reorganizar el proyecto contando con tres integrantes y adaptar el acta fundacional y la distribución de responsabilidades.

Gonzalo Gómez Cabezas creó el fork de UVLHub y la rama `trunk`, estableciendo así la base del flujo de trabajo EGCFlow.

**Referencia:** [Acta de reunión nº 02](reuniones/reunion-02.md).

## 20/11/2026 — Selección de Work Items

Se confirmó la composición definitiva del equipo y se seleccionaron cinco Work Items: los dos comunes y tres individuales (dos de dificultad alta y uno de dificultad media).

| Issue | Work Item | Categoría |
| --- | --- | --- |
| [#2](https://github.com/GonzaloGomez29/VideojuegosHub/issues/2) | WI-newdataset | Común |
| [#3](https://github.com/GonzaloGomez29/VideojuegosHub/issues/3) | WI-fakenodo | Común |
| [#6](https://github.com/GonzaloGomez29/VideojuegosHub/issues/6) | Two-factor authentication (2FA) | High |
| [#7](https://github.com/GonzaloGomez29/VideojuegosHub/issues/7) | Active session management | High |
| [#8](https://github.com/GonzaloGomez29/VideojuegosHub/issues/8) | Embeddable badge (for GitHub/Websites) | Medium |

También se registraron en el repositorio las tareas complementarias de DevOps relativas a la adaptación de la integración continua ([#4](https://github.com/GonzaloGomez29/VideojuegosHub/issues/4)) y la automatización de las releases ([#5](https://github.com/GonzaloGomez29/VideojuegosHub/issues/5)).

**Referencia:** [Acta de reunión nº 03](reuniones/reunion-03.md).

## 23/11/2026 — Revisión del proyecto con el tutor

Durante la revisión del proyecto se identificaron dos aspectos a mejorar:

- Limpiar el repositorio de los commits previos al proyecto.
- Completar los campos de las issues, especialmente las asignaciones y el tipo.

Estas observaciones quedan registradas para su resolución y posterior seguimiento.

## 26/11/2026 — Documentación de las reuniones e integración en trunk

Javier Jiménez Galván redactó e incorporó las tres actas de las reuniones iniciales en `docs/reuniones/`, mediante la rama `docs/9-actas-reuniones`. Se sincronizó dicha rama con `trunk` para incorporar los últimos cambios de configuración de Pytest y posteriormente se integraron las actas en `trunk`. La rama de tarea se eliminó y el equipo dio por finalizada la tarea de documentación.

**Referencias:** [Issue #9](https://github.com/GonzaloGomez29/VideojuegosHub/issues/9).

## 26/11/2026 — Actualización del acta fundacional

Los tres integrantes aprobaron una modificación de los acuerdos internos para adaptar el procedimiento de trabajo al tamaño definitivo del equipo. Jiayi Zhang incorporó la versión actualizada del acta fundacional al repositorio.

Los cambios aprobados fueron los siguientes:

- Corregir las referencias a cuatro integrantes y cuatro roles, reflejando la composición real de tres personas.
- Eximir las tareas exclusivamente documentales de la revisión obligatoria por otro integrante, permitiendo que su autor las integre en `trunk`.
- Mantener la revisión por otro integrante para las tareas que afecten al código, la configuración o la automatización del proyecto.
- Mantener las restantes normas de EGCFlow y las comprobaciones de integración continua.

Se adaptaron los apartados 3, 5.3, 5.5, 5.6 y 6.3 del acta fundacional para que los acuerdos fueran coherentes entre sí.

**Referencia:** [Issue #11](https://github.com/GonzaloGomez29/VideojuegosHub/issues/11).

## 26/11/2026 — Descomposición y reparto de WI-newdataset

Los tres integrantes celebraron una reunión en la que se dividió el Work Item común WI-newdataset (#2) en seis subissues. Javier Jiménez Galván asumió la definición del formato CSV (#12) y la adaptación de la subida y almacenamiento (#13); Gonzalo Gómez Cabezas, la validación (#14) y la adaptación de los metadatos y métricas (#15); y Jiayi Zhang (Susana), la búsqueda, filtrado y visualización (#16) y la adaptación de los elementos específicos de UVL (#17).

La división permitió distribuir el trabajo y organizar las dependencias entre tareas, tomando la especificación del CSV como referencia para las siguientes implementaciones.

**Referencias:** [Acta de reunión nº 04](reuniones/reunion-04.md), [issue #2](https://github.com/GonzaloGomez29/VideojuegosHub/issues/2).

## 27/11/2026 — Definición de la estructura y validez del CSV

Javier Jiménez Galván completó la issue #12, correspondiente a WI-newdataset (#2). Se definió el contrato de datos del CSV, incluyendo las columnas, los formatos admitidos y las reglas de validación. Se incorporaron ocho archivos de ejemplo para facilitar el desarrollo y las pruebas de las siguientes tareas.

La tarea documental se integró en `trunk` conforme a los acuerdos del acta fundacional.

**Referencias:** [Issue #12](https://github.com/GonzaloGomez29/VideojuegosHub/issues/12), [especificación del CSV](datasets/csv-specification.md).

## 28–29/11/2026 — Adaptación de la subida y almacenamiento de CSV

Javier Jiménez Galván desarrolló la issue #13, adaptando la subida y el almacenamiento de archivos al nuevo dominio de VideojuegosHub. Se estableció la asociación directa de los CSV a los datasets y se actualizaron las pruebas automatizadas correspondientes.

**Referencia:** [Issue #13](https://github.com/GonzaloGomez29/VideojuegosHub/issues/13).

## 30/11/2026 — Revisión e integración de la subida de CSV

Gonzalo Gómez Cabezas revisó la issue #13 conforme al procedimiento establecido en EGCFlow. Durante la revisión se corrigieron incidencias en las pruebas y se ajustó la configuración de integración continua para contemplar las ramas `feat/**`.

Tras superar los workflows de comprobación de commits, Python Lint y Pytest, la tarea se integró en `trunk` ese mismo día.

**Referencias:** [Issue #13](https://github.com/GonzaloGomez29/VideojuegosHub/issues/13), [issue #4](https://github.com/GonzaloGomez29/VideojuegosHub/issues/4).

## 01/12/2026 — Implementación de la validación del CSV

Gonzalo Gómez Cabezas desarrolló la issue #14 tomando como referencia la especificación definida en la issue #12. Se incorporó la validación de los archivos CSV tanto durante la subida temporal como antes de la creación definitiva del dataset, junto con los mensajes de error y las pruebas correspondientes.

Los tres workflows de integración continua finalizaron correctamente, quedando la tarea preparada para su revisión.

**Referencia:** [Issue #14](https://github.com/GonzaloGomez29/VideojuegosHub/issues/14).

## 02/12/2026 — Revisión de la validación del CSV

Javier Jiménez Galván revisó la issue #14, comprobando su adecuación a la especificación y su compatibilidad con las funcionalidades previamente integradas. Las pruebas funcionales confirmaron el rechazo de los siete CSV inválidos y la creación local de un dataset a partir del archivo válido.

Durante la revisión se identificaron dos casos límite relacionados con los valores numéricos y el tratamiento de comillas, que Gonzalo corrigió ese mismo día. Queda pendiente comprobar las correcciones y el resultado de la CI antes de la integración en `trunk`, prevista para el 02/12/2026.

**Referencia:** [Issue #14](https://github.com/GonzaloGomez29/VideojuegosHub/issues/14).

## 02/12/2026 — Adaptación de los metadatos y métricas al dominio de videojuegos

Gonzalo Gómez Cabezas desarrolló la issue #15, orientada a adaptar los metadatos y las métricas de los datasets al dominio de los videojuegos. Jiayi Zhang (Susana) realizó la revisión de la tarea ese mismo día, conforme al procedimiento de revisión entre integrantes establecido en EGCFlow.

**Referencia:** [Issue #15](https://github.com/GonzaloGomez29/VideojuegosHub/issues/15).

## 03/12/2026 — Seguimiento del dataset y reparto de WI-fakenodo

Los tres integrantes celebraron una reunión para poner en común los avances. En ese momento quedaban pendientes las dos últimas subissues de WI-newdataset (#16 y #17), asignadas a Jiayi Zhang.

Se dividió WI-fakenodo (#3) en tres subissues y se asignaron de la siguiente manera: Gonzalo Gómez Cabezas desarrollaría el servicio simulado de Zenodo (#19), Jiayi Zhang se encargaría de la lógica de versiones y DOI (#20) y Javier Jiménez Galván realizaría la integración con VideojuegosHub (#21).

**Referencias:** [Acta de reunión nº 05](reuniones/reunion-05.md), [issue #3](https://github.com/GonzaloGomez29/VideojuegosHub/issues/3).

## 03/12/2026 — Avances en las tareas restantes de WI-newdataset

Jiayi Zhang realizó la issue #16, relativa a la búsqueda, filtrado y visualización de los datasets. Gonzalo Gómez Cabezas revisó la tarea y no comunicó incidencias en su revisión.

**Referencia:** [Issue #16](https://github.com/GonzaloGomez29/VideojuegosHub/issues/16).

## 04/12/2026 — Desarrollo y revisión del servicio simulado de Zenodo

Gonzalo Gómez Cabezas desarrolló la primera subissue de WI-fakenodo (#19). Javier Jiménez Galván revisó los cambios y comprobó los workflows de integración continua y el funcionamiento del servicio en el entorno de desarrollo.

Las pruebas confirmaron las operaciones principales de creación y publicación de registros. Durante la revisión se detectó una incidencia en el tratamiento de peticiones con un formato no válido, que se trasladó al autor para su corrección antes de la integración.

**Referencia:** [Issue #19](https://github.com/GonzaloGomez29/VideojuegosHub/issues/19).

## 05–06/12/2026 — Gestión de versiones y DOI en Fakenodo

Jiayi Zhang desarrolló la issue #20 el día 5 de diciembre, incorporando la gestión de versiones y DOI al servicio simulado. Gonzalo Gómez Cabezas revisó la tarea el día 6 y comunicó un resultado satisfactorio.

**Referencia:** [Issue #20](https://github.com/GonzaloGomez29/VideojuegosHub/issues/20).

## 08/12/2026 — Reparto de las funcionalidades de seguridad

Gonzalo Gómez Cabezas y Javier Jiménez Galván se reunieron para distribuir los dos Work Items de dificultad alta. Gonzalo asumió la autenticación de doble factor (#6) y Javier la gestión de sesiones activas (#7).

**Referencias:** [Acta de reunión nº 06](reuniones/reunion-06.md), [issue #6](https://github.com/GonzaloGomez29/VideojuegosHub/issues/6), [issue #7](https://github.com/GonzaloGomez29/VideojuegosHub/issues/7).

## 10/12/2026 — Integración de VideojuegosHub con Fakenodo

Javier Jiménez Galván desarrolló la issue #21 a partir de `trunk`, donde ya se encontraban integradas las subissues #19 y #20. Se adaptó VideojuegosHub para utilizar el servicio simulado en el entorno de desarrollo, manteniendo la compatibilidad con Zenodo.

Se verificó la publicación de un dataset CSV sin token, el almacenamiento del DOI y el acceso al registro publicado desde la interfaz. Las pruebas automatizadas y las comprobaciones de calidad se superaron en el entorno local. Tras una revisión interna del código se realizaron ajustes en las pruebas.

Gonzalo Gómez Cabezas revisó la tarea. Tras dicha revisión, la rama se integró en `trunk`, completando la integración de las tres subissues de WI-fakenodo. La integración de la issue #21 está confirmada a fecha de 11/12/2026.

**Referencia:** [Issue #21](https://github.com/GonzaloGomez29/VideojuegosHub/issues/21).

## 10/12/2026 — Primera release, publicación de la imagen y despliegue

Gonzalo Gómez Cabezas, como responsable de DevOps, realizó la primera release de VideojuegosHub, publicó la imagen del proyecto en Docker Hub y desplegó la aplicación en Render.

También corrigió incidencias en los workflows de despliegue continuo (CD), dando continuidad al trabajo de automatización de la entrega del proyecto.

**Referencia:** [Issue #5](https://github.com/GonzaloGomez29/VideojuegosHub/issues/5).

## 10/12/2026 — Implementación de la autenticación de doble factor

Gonzalo Gómez Cabezas desarrolló la issue #6, incorporando la autenticación de doble factor y su gestión desde el perfil de usuario. La tarea quedó disponible para su revisión por otro integrante del equipo.

**Referencia:** [Issue #6](https://github.com/GonzaloGomez29/VideojuegosHub/issues/6).

## 11/12/2026 — Revisión e integración de la autenticación de doble factor

Javier Jiménez Galván revisó los cambios de la issue #6 y comprobó el arranque de la aplicación con la nueva versión y el acceso normal de un usuario sin el doble factor activado. Durante la revisión se identificaron aspectos de seguridad susceptibles de mejora.

Gonzalo Gómez Cabezas integró su rama en `trunk`. Posteriormente, Javier actualizó su base de trabajo para desarrollar la gestión de sesiones sobre la versión que ya incorporaba la autenticación de doble factor.

**Referencia:** [Issue #6](https://github.com/GonzaloGomez29/VideojuegosHub/issues/6).

## 11/12/2026 — Implementación y validación de la gestión de sesiones activas

Javier Jiménez Galván desarrolló la issue #7 en la rama `feat/7-gestion-sesiones-activas`. La funcionalidad permite consultar y cerrar las sesiones de la cuenta, invalidar su autenticación persistente y cerrar las demás sesiones al cambiar la contraseña. Se mantuvo la compatibilidad con el doble factor.

Durante el desarrollo se revisaron los cambios, se reforzaron las pruebas y se corrigieron incidencias de concurrencia. Las comprobaciones automatizadas finalizaron con 428 pruebas superadas y un 95 % de cobertura. También se realizaron pruebas funcionales en el entorno local, con resultado satisfactorio, y se superaron las comprobaciones de calidad del código.

Gonzalo Gómez Cabezas revisó la tarea y señaló una limitación en la identificación de la IP del cliente cuando la aplicación se encuentra detrás de un proxy. Se decidió mantener la implementación validada, con la limitación documentada, para evitar posibles regresiones antes de la entrega. Tras la revisión, Javier Jiménez Galván integró su rama en `trunk` el mismo 11 de diciembre, siguiendo el procedimiento de trabajo aplicado por el equipo.

**Referencia:** [Issue #7](https://github.com/GonzaloGomez29/VideojuegosHub/issues/7).

## 11/12/2026 — Despliegue final y entrega del proyecto

Tras la integración de la gestión de sesiones activas, Gonzalo Gómez Cabezas, como responsable de DevOps, se encarga del despliegue final de VideojuegosHub. Javier Jiménez Galván actualiza el diario de equipo y las actas de las últimas reuniones para completar la documentación de la entrega.

La entrega del proyecto está prevista para el 11 de diciembre de 2026, coincidiendo con el cierre de esta fase de desarrollo.

**Referencia:** [Issue #5](https://github.com/GonzaloGomez29/VideojuegosHub/issues/5).

## Ajuste del alcance del proyecto — WI Embeddable badge

El equipo decidió no llevar a cabo la issue #8, correspondiente al Work Item de dificultad media Embeddable badge (for GitHub/Websites), debido a circunstancias personales que afectaron a la disponibilidad de Jiayi Zhang (Susana). Esta decisión supone una reducción del alcance inicialmente previsto. Se registra únicamente su repercusión sobre la planificación del proyecto, sin recoger detalles personales. No se dispone de la fecha exacta de la decisión ni de confirmación de su comunicación o aprobación por el tutor.

**Referencia:** [Issue #8](https://github.com/GonzaloGomez29/VideojuegosHub/issues/8).

## Seguimiento del procedimiento de trabajo EGCFlow

Durante el desarrollo se han utilizado issues con responsables, ramas de tarea a partir de `trunk`, comprobaciones de integración continua y revisiones entre integrantes. Las observaciones detectadas en las revisiones se han trasladado a los autores para su corrección.

Para facilitar la coordinación del equipo, se ha aplicado una adaptación práctica del procedimiento de integración: el autor de cada rama realiza su integración en `trunk` después de la revisión favorable de otro integrante y de las comprobaciones correspondientes. Esta adaptación mantiene la revisión independiente de las tareas de código y no elimina los controles de calidad. Las tareas exclusivamente documentales mantienen la excepción acordada el 26 de noviembre.

La adaptación se recoge aquí como práctica del equipo, sin atribuirle una fecha concreta de aprobación ni afirmar que el acta fundacional ya haya sido modificada para reflejarla.

## Estado del proyecto a 11/12/2026

| Work Item o tarea | Estado según el seguimiento disponible |
| --- | --- |
| [#2](https://github.com/GonzaloGomez29/VideojuegosHub/issues/2) — WI-newdataset | Subissues #12 y #13 integradas; #14, #15 y #16 desarrolladas y revisadas. #17 asignada a Jiayi Zhang. Pendiente de confirmar el estado de #17 y las integraciones restantes. |
| [#3](https://github.com/GonzaloGomez29/VideojuegosHub/issues/3) — WI-fakenodo | Las tres subissues (#19, #20 y #21) están integradas en `trunk`. |
| [#6](https://github.com/GonzaloGomez29/VideojuegosHub/issues/6) — Two-factor authentication | Desarrollada, revisada e integrada en `trunk`. |
| [#7](https://github.com/GonzaloGomez29/VideojuegosHub/issues/7) — Active session management | Desarrollada, validada localmente, revisada e integrada en `trunk` el 11/12/2026. No consta la confirmación del resultado final de la CI remota. |
| [#8](https://github.com/GonzaloGomez29/VideojuegosHub/issues/8) — Embeddable badge | No se llevará a cabo por decisión del equipo ante una circunstancia personal que afecta a la disponibilidad. Pendiente de confirmar su comunicación al tutor y el estado de cierre de la issue. |
| [#4](https://github.com/GonzaloGomez29/VideojuegosHub/issues/4) y [#5](https://github.com/GonzaloGomez29/VideojuegosHub/issues/5) — DevOps | Avances en CI/CD, primera release, publicación de imagen en Docker Hub y despliegue en Render. Despliegue final a cargo de Gonzalo Gómez Cabezas el 11/12/2026. |

### Comprobaciones de cierre y entrega

- [x] Integrar la issue #7 en `trunk` tras la revisión de otro integrante.
- [ ] Confirmar el resultado final de la CI de la issue #7.
- [ ] Confirmar la finalización del despliegue y de la entrega del proyecto, previstos para el 11/12/2026.
- [ ] Confirmar el estado final de la issue #17 y las integraciones restantes de WI-newdataset.
- [ ] Confirmar la comunicación del ajuste de alcance de la issue #8 al tutor y su reflejo en el repositorio, así como el cierre de las tareas complementarias de DevOps.
- [ ] Comprobar el cierre de las observaciones del tutor y actualizar el acta fundacional si procede para reflejar el procedimiento de integración aplicado.
