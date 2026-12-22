# ADR 0004: documentación con Markdown, Pandoc y Typst

- **Estado:** aceptada
- **Fecha:** 2026-12-22

## Contexto

Cada fase actualiza un PDF acumulativo con portada, índice paginado, tablas, código y diagramas. Debe
poder regenerarse en cualquier equipo.

## Decisión

El Markdown es la fuente única. Pandoc lo convierte a Typst y Typst genera el PDF. Ambos se instalan como
paquetes de Python con versión bloqueada. Los diagramas se escriben en Mermaid y se versionan también
como PNG, para que generar el PDF no requiera Node.js.

## Alternativas

- **LaTeX:** excelente tipografía, pero una distribución pesada y externa a `uv.lock`.
- **HTML y navegador:** flexible, pero depende de la versión del navegador y complica el índice paginado.
- **WeasyPrint:** requiere bibliotecas nativas adicionales en Windows.

## Consecuencias

- Solo se usan las fuentes incluidas en Typst, para obtener el mismo resultado en cualquier equipo.
- Quien modifique un diagrama debe reexportar su PNG con `--diagrams`; no se detecta automáticamente si
  se olvida.
- El script verifica la estructura del PDF. El aspecto visual requiere revisión humana.
