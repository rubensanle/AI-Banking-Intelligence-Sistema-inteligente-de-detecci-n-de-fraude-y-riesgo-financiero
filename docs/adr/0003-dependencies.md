# ADR 0003: uv, Python 3.12 y grupos de dependencias

- **Estado:** aceptada
- **Fecha:** 2026-12-22

## Contexto

El stack completo supera los 200 paquetes. Cada fase necesita solo una parte y el resultado debe
reproducirse en otro equipo.

## Decisión

- `pyproject.toml` declara versiones mínimas y `uv.lock` fija las exactas, para todas las plataformas.
- Solo Python 3.12. Es la versión mínima que exigen las versiones actuales de scikit-learn, SHAP,
  XGBoost, SciPy y Fairlearn.
- Un grupo por ámbito (`data`, `ml`, `api`...). Por defecto se instalan los que necesita el código
  existente: `dev` y `docs` desde la FASE 0, `data` y `notebooks` desde la FASE 1, `warehouse`
  desde la FASE 2, `features` (scikit-learn) desde la FASE 3 y `models` (LightGBM y XGBoost) desde la
  FASE 4.

## Alternativas

- **pip y `requirements.txt`:** universal, pero sin un lock multiplataforma propio.
- **Poetry:** solución madura y equivalente; uv además gestiona las versiones de Python.
- **Conda:** útil para binarios no Python, que aquí no hacen falta.

## Consecuencias

- Evidently exige `plotly<6`, así que Plotly queda en la versión 5 para todo el proyecto. Se revisará en
  la FASE 9.
- Los grupos `ml`, `xai`, `api`, `app` y `monitoring` están resueltos, pero no se han instalado ni probado.
- El proveedor de LLM se elegirá en la FASE 8, por lo que todavía no tiene dependencia.
