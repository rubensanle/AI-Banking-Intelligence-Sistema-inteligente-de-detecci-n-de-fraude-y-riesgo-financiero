# Datos

Esta carpeta es local: Git ignora todo su contenido salvo este archivo. Los datasets no se
redistribuyen, por tamaño y por las condiciones de Kaggle.

| Dataset | Uso | Estado | Fuente |
|---|---|---|---|
| IEEE-CIS Fraud Detection | Principal | Integrado | <https://www.kaggle.com/competitions/ieee-fraud-detection/data> |
| Credit Card Fraud Detection | Benchmark independiente | Pendiente | <https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud> |
| PaySim | Simulación opcional; **datos sintéticos** | No integrado | <https://www.kaggle.com/datasets/ealaxi/paysim1> |

## Preparar IEEE-CIS

1. Acepta las reglas de la competición en Kaggle y descarga los archivos.
2. Copia en `data/raw/ieee-cis/` estos cuatro: `train_transaction.csv`, `train_identity.csv`,
   `test_transaction.csv` y `test_identity.csv`. `sample_submission.csv` no se utiliza.
3. Ejecuta `uv run bankguard ingest`. Si un archivo está incompleto o alterado, lo indicará.

Después, `uv run bankguard features` calcula las variables de los modelos en `data/processed/ieee-cis/`.

Hacen falta unos 1,4 GB para los CSV, 0,1 GB para el Parquet y 0,2 GB para las variables.

## Organización

```text
data/raw/<dataset>/        archivos originales, nunca se modifican
data/interim/<dataset>/    Parquet tipado y validado
data/processed/            tablas listas para entrenar
```

Los tres datasets tienen variables y orígenes distintos, por lo que nunca se combinan.
Para guardarlos fuera del repositorio, define `BANKGUARD_DATA_DIR`.
