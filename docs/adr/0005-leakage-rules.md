# ADR 0005: cliente aproximado y reglas contra el leakage

- **Estado:** propuesta; se decidirá al empezar la FASE 3
- **Fecha:** 2026-12-23

## Contexto

IEEE-CIS no identifica al cliente. En el análisis exploratorio, la combinación de `card1`, `addr1` y el
día de inicio deducido de `D1` agrupa las operaciones de forma coherente. Tras un fraude etiquetado, las
siguientes operaciones de esa entidad son fraude con mucha más frecuencia. No se sabe si es conducta del
defraudador, efecto del etiquetado o ambas cosas.

## Decisión propuesta

1. Usar esa entidad solo para calcular agregados de comportamiento, nunca como variable del modelo.
2. No usar etiquetas pasadas como variable. Si se estudia, será simulando un retraso de confirmación.
3. Validar con particiones temporales separadas por un intervalo, no con muestreo aleatorio.
4. Informar aparte del rendimiento en el primer fraude de cada entidad, que es el caso más difícil y útil.

## Alternativas

- **Solo `card1`:** más simple, pero mezcla a muchos clientes: la señal posterior a un fraude es mucho
  más débil.
- **Ignorar al cliente:** evita la hipótesis, pero renuncia a las variables de comportamiento.
- **Usar el historial de fraude sin retraso:** daría métricas excelentes que no se cumplirían en producción.

## Consecuencias

- Los resultados serán más bajos que los de soluciones que usan esa información, pero creíbles.
- La entidad puede unir a personas distintas o separar a una misma, y esa incertidumbre se documentará.
