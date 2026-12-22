# Datos

Esta carpeta es local: Git ignora todo su contenido salvo este archivo. Los datasets no se
redistribuyen, por tamaño y por las condiciones de Kaggle. **Todavía no se ha descargado ninguno**;
la adquisición corresponde a la FASE 1.

| Dataset | Uso | Fuente |
|---|---|---|
| IEEE-CIS Fraud Detection | Principal | <https://www.kaggle.com/competitions/ieee-fraud-detection/data> |
| Credit Card Fraud Detection | Benchmark independiente | <https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud> |
| PaySim | Simulación opcional; **datos sintéticos** | <https://www.kaggle.com/datasets/ealaxi/paysim1> |

Organización prevista:

```text
data/raw/<dataset>/        archivos originales, nunca se modifican
data/interim/<dataset>/    Parquet tipado y validado
data/processed/            tablas listas para entrenar
```

Los tres datasets tienen variables y orígenes distintos, por lo que nunca se combinan.
Para guardarlos fuera del repositorio, define `BANKGUARD_DATA_DIR`.
