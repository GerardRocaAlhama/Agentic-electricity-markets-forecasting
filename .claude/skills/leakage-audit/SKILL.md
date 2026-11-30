---
name: leakage-audit
description: Auditoría de fugas de datos y de métricas de un PR de Data o Modeling antes de aprobarlo. Úsala como Critic en cada PR que añada variables, modelos o toque el backtest.
---

# Auditoría de fugas

Regla de oro: para predecir el día de entrega D solo vale lo publicado **antes de las
12:00 CET (11:00 UTC en invierno, 10:00 UTC en verano) de D-1**.

## 1. Inventario de variables

Lista cada variable que entra al modelo (o que el PR añade a `data/processed/`). Para cada
una, rellena:

| Variable | ¿Previsión o real? | `published_at_utc` o hora documentada | ¿Antes del corte? | Test que lo comprueba |
|---|---|---|---|---|

Falla si:

- Es un **valor real** del día D (demanda real, generación real, meteo de reanálisis,
  precio de D) usado como variable.
- Es una previsión sin hora de publicación ni línea en `docs/decisions.md` que la
  justifique.
- No hay test.

## 2. Corte temporal en el código

- Busca dónde se filtra por fecha: `grep -rn "published_at_utc\|cutoff\|as_of" src/`.
- Comprueba que el corte se calcula en hora de Madrid y se pasa a UTC (cambios de hora).
- Retardos del precio: el más reciente permitido es el del día D-1 (OMIE lo publica en
  D-2 hacia las 13:00, así que existe a las 12:00 de D-1). El precio de D **nunca**.
- `shift`, `rolling`, `resample`: revisa que no miren hacia delante (`center=True`,
  `shift(-k)`, `bfill`, interpolaciones a través del corte).

## 3. Backtest

- Train y test separados por fecha de entrega; nada del periodo de test en el ajuste.
- Escaladores, imputación, selección de variables e hiperparámetros ajustados solo con
  train de cada ventana.
- Días de 23/25 horas (92/100 cuartos) presentes y bien alineados.
- El ingenuo se evalúa en exactamente los mismos días y periodos que el modelo.

## 4. Plausibilidad de métricas

- Compara con el ingenuo: rMAE = MAE_modelo / MAE_ingenuo.
- En la literatura (Lago et al. 2021), LEAR y DNN quedan típicamente en rMAE ~0,6–0,8 en
  mercados europeos. Un rMAE < 0,4 es sospechoso hasta demostrar lo contrario.
- Mira el error por mes y por hora: una mejora concentrada en unas pocas horas o en un
  periodo raro suele ser un bug.

## 5. Prueba de humo

Si puedes, ejecuta una de estas:

- Desplaza una variable un día hacia delante: si el error **mejora**, hay fuga.
- Sustituye una previsión por ruido: si el error apenas cambia, la variable no aporta
  (o se está usando otra cosa en su lugar).

## Resultado

Escribe en el PR el inventario (tabla), las fallas con fichero y línea y el veredicto.
Lo que no puedas comprobar va como "no verificado".
