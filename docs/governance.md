# Gobernanza del modelo

> Marco de trabajo para una **simulación educativa**. Toma ideas de la regulación y de las guías
> supervisoras, pero no certifica el cumplimiento de ninguna.

## Qué riesgo tiene este modelo

| Riesgo | Cómo se controla | Qué queda sin resolver |
| --- | --- | --- |
| Un fraude no se marca | Se publica cuántos se escapan y de qué tipo | Parte del fraude no se distingue de lo normal |
| Se molesta a un cliente legítimo | Revisión humana, límite de alertas y precisión publicada | El coste de la molestia es un supuesto |
| El modelo trata peor a un colectivo | Se comparan grupos de operaciones | No hay atributos protegidos: no se puede evaluar con personas |
| Nadie entiende una decisión | Razones de cada alerta con SHAP | Muchas variables del proveedor no tienen significado público |
| El fraude cambia y el modelo envejece | Umbrales de aviso definidos abajo | Sin etiquetas recientes no se sabe si acierta menos |
| Resultados demasiado optimistas | Validación temporal y prueba reservada | Un solo dataset, de seis meses |

## Marco de referencia

- **Reglamento europeo de IA (2024/1689).** Su anexo III considera de alto riesgo evaluar la solvencia de
  las personas, con una excepción para los sistemas que detectan fraude financiero. Este modelo solo
  ordena operaciones para revisarlas. Usarlo para decidir sobre crédito quedaría fuera de la excepción.
- **RGPD, artículo 22.** Limita las decisiones basadas únicamente en tratamientos automatizados con efectos
  importantes para una persona. Por eso ninguna operación se bloquea sin intervención humana.
- **Guía de riesgo de modelo de EE. UU. (SR 26-2).** Sustituyó en abril de 2026 a SR 11-7. Pide un control
  proporcional al riesgo de cada modelo. De ahí la separación entre desarrollo, validación y uso.

Es un resumen orientativo, no asesoramiento jurídico. En una entidad real, cumplimiento y asesoría
jurídica decidirían qué se aplica.

## Supervisión humana

| Nivel | Probabilidad | Qué hace el analista |
| --- | --- | --- |
| Crítico | 50 % o más | Revisión inmediata |
| Alto | 20 % a 50 % | Revisión en el día |
| Medio | 5 % a 20 % | Revisión si queda capacidad |
| Bajo | Menos de 5 % | Sin revisión; muestreo aleatorio para control |

Los límites son una propuesta. Se fijaron con la tabla de umbrales de validación, no con la prueba.

1. **La persona decide.** El modelo propone un orden y sus razones; no bloquea ni aprueba.
2. **La razón no es una prueba.** SHAP explica el modelo, no demuestra que haya fraude.
3. **Se puede discrepar.** El analista registra su decisión y el motivo. Esa etiqueta alimenta el siguiente
   entrenamiento.
4. **Se revisa también lo que no se marca.** Sin una muestra de riesgo bajo, los fraudes que el modelo
   ignora nunca se descubrirían.
5. **Se puede parar.** Si falla un control, se vuelve a las reglas de la FASE 2, que no dependen del modelo.

## Cuándo actuar

Valores propuestos para esta simulación. En producción se ajustarían con la experiencia.

| Señal | Aviso | Parada y revisión |
| --- | --- | --- |
| PR-AUC de cuatro semanas | Por debajo del límite inferior del intervalo de prueba | Por debajo de la PR-AUC de las reglas o de un modelo lineal |
| Precisión con la capacidad diaria | Cae 10 puntos | Cae 20 puntos |
| Media predicha frente a la tasa real | Se separan un 25 % | Se separan un 50 % |
| PSI de la puntuación | Más de 0,10 | Más de 0,25 |
| PSI de las 20 variables con más peso | Más de 0,10 en alguna | No para: cambiar los datos no prueba un fallo |
| Columna ausente de golpe | Cualquiera de las habituales | Varias de las 20 principales a la vez |

La precisión y la PR-AUC tardan en conocerse, porque el fraude se confirma semanas después. El PSI y las
ausencias avisan antes, ya que no necesitan etiquetas.

`uv run bankguard monitor` calcula estas señales con los límites de `configs/monitoring.yaml` y escribe la
[vigilancia del modelo](reports/monitoring.md). **Sin etiquetas suficientes, el rendimiento queda como «no se
puede saber»**: un cambio en los datos es un motivo para mirar, no la prueba de que el modelo falla.

## Cómo se ha validado

1. **Orden temporal.** Cada modelo se juzga con semanas posteriores a las que aprende y una de separación.
2. **Elección antes de la prueba.** Ajustes, estrategia y calibración se deciden con datos anteriores.
   `configs/final_model.json` recoge la elección.
3. **Una sola apertura.** La prueba se usó una vez, con el modelo ya elegido. Volver a elegir a la vista de
   su resultado la invalidaría.
4. **Incertidumbre.** Los intervalos remuestrean días completos, no operaciones.
5. **Referencias.** Se compara con el azar, con reglas y con modelos sencillos.

En un banco, un equipo independiente repetiría la validación. Aquí la hace quien desarrolla el modelo, y es
una limitación.

## Trazabilidad

| Pregunta | Dónde se responde |
| --- | --- |
| ¿Con qué datos se entrenó? | Huella del dataset de variables, en `artifacts/final/manifest.json` |
| ¿Es este el modelo que se evaluó? | Huella SHA-256: al cargarlo se comprueba y, si cambia, se rechaza |
| ¿Qué alternativas se probaron? | MLflow (`artifacts/mlflow`) y [Selección del modelo](reports/model_selection.md) |
| ¿Qué versión se usa y cuál había antes? | Registro de MLflow: `uv run bankguard models` |
| ¿Por qué se eligió? | ADR 0009 y `configs/final_model.json` |
| ¿Con qué código y versiones? | Git, `uv.lock` y las versiones guardadas en el manifiesto |
| ¿Por qué se marcó esta operación? | Contribuciones SHAP, que suman exactamente la probabilidad mostrada |

Cada informe se genera con un comando y un test comprueba que la documentación cita sus cifras vigentes.

## Quién hace qué

En este proyecto todo lo hace una persona. En una entidad, el reparto mínimo sería:

| Función | Responsabilidad |
| --- | --- |
| Dueño del modelo (fraude) | Uso previsto, capacidad de revisión y umbrales |
| Desarrollo | Datos, entrenamiento y documentación |
| Validación independiente | Repetir resultados y aprobar o rechazar |
| Analistas | Revisar, decidir y registrar el motivo |
| Cumplimiento y privacidad | Base legal, derechos del cliente y conservación |
| Auditoría interna | Comprobar que lo anterior ocurre |

## Checklist antes de publicar una versión

- [ ] Los datos superan los controles de calidad y sus huellas quedan registradas.
- [ ] La elección está versionada y se tomó antes de abrir la prueba.
- [ ] La PR-AUC mejora a la versión anterior en el mismo periodo.
- [ ] Las probabilidades siguen calibradas.
- [ ] Ningún grupo empeora sin explicación.
- [ ] La Model Card está actualizada.
- [ ] Hay una versión anterior a la que volver, y se ha probado `bankguard activate-model`.
