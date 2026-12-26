# Convenciones de trabajo

## Idioma y nombres

- Código, docstrings, nombres y mensajes de commit en **inglés**; documentación en **español**.
- El README está en los dos idiomas. Un cambio en `README.md` se traslada a `README.en.md`.
- Módulos, funciones y variables en `snake_case`; clases en `PascalCase`; constantes en
  `UPPER_SNAKE_CASE`.
- Los nombres llevan la unidad cuando hay ambigüedad: `amount_usd`, `window_hours`.
- Tablas SQL en `snake_case`, con prefijo de capa: `stg_`, `int_`, `fct_`, `dim_`.
- Notebooks numerados por orden de lectura: `01_ieee_transactions_overview.ipynb`.

## Código

- Ruff decide el estilo y mypy se ejecuta en modo estricto. Una excepción (`noqa`, `type: ignore`)
  indica siempre su regla concreta.
- Docstrings en formato Google. Los comentarios explican el porqué, no lo que ya dice el código.
- Los errores previsibles derivan de `BankGuardError`; no se captura `Exception` de forma genérica.
- Se usa `logging.getLogger(__name__)`. `print` queda reservado a los puntos de entrada.
- Los notebooks exploran e importan de `src/`. Una lógica que se reutiliza se mueve al paquete.
- Las dependencias entre módulos siguen el sentido del diagrama de la documentación técnica.

## Dependencias

Cada dependencia pertenece al grupo de la fase que la necesita y se declara en `pyproject.toml`.
Después se ejecuta `uv lock` y se versiona `uv.lock` junto al cambio.

## Git

El propietario del repositorio es la única persona que ejecuta `add`, `commit` y `push`. Las
herramientas de IA pueden modificar archivos y proponer comandos, pero no alterar el historial.

1. Se trabaja sobre `main`, con un commit por unidad de cambio revisable. La integración
   continua se ejecuta en cada subida; con más personas convendría usar ramas y pull requests.
2. Antes de cada commit se revisa `git diff` y se ejecutan las comprobaciones.
3. Los mensajes siguen Conventional Commits: `tipo(ámbito): descripción en imperativo`.

| Tipo | Uso |
|---|---|
| `feat` | Funcionalidad nueva |
| `fix` | Corrección de un error |
| `docs` | Solo documentación |
| `test` | Solo tests |
| `refactor` | Cambio interno sin efecto externo |
| `chore` | Dependencias, configuración y mantenimiento |

Los hooks de `.pre-commit-config.yaml` son opcionales. Se activan con `uv run pre-commit install`,
que escribe en `.git/hooks`, y a partir de ahí se ejecutan en cada commit.

## Definición de terminado

Un cambio está terminado cuando pasan los tests, Ruff y mypy, la documentación afectada está
actualizada y, si cierra una fase, el PDF se ha regenerado.
