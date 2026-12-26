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
  existente. Con la FASE 9 son todos menos `serving`, que solo
  usa el contenedor de la API.

## Alternativas

- **pip y `requirements.txt`:** universal, pero sin un lock multiplataforma propio.
- **Poetry:** solución madura y equivalente; uv además gestiona las versiones de Python.
- **Conda:** útil para binarios no Python, que aquí no hacen falta.

## Consecuencias

- Las vulnerabilidades se revisan con `uv audit`. El 2026-12-26 hay dos avisos sin corrección publicada:
  LightGBM (CVE-2026-92786), que exige cargar un modelo manipulado, y Pillow (CVE-2026-137940), en una función que
  no se usa. Se aceptan hasta que haya versión corregida.
- Evidently, previsto para la FASE 9, se descartó: no funciona con pandas 3 y exige `plotly<6`. Ver el
  [ADR 0014](0014-monitoring.md). Los gráficos se hacen con Matplotlib, Power BI y Streamlit.
- El proveedor de LLM se eligió en la FASE 8: Claude, con su biblioteca oficial. Ver el
  [ADR 0012](0012-assistant.md).
