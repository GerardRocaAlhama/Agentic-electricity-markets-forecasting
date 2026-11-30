# Revisión de literatura: qué modelos probar y cómo evaluarlos

Agente Research · 2026-11-30. Objetivo: precio day-ahead de España (OMIE, zona ES) a 15 min,
con un modelo horario entrenado desde 2019 y un modelo de forma intrahoraria entrenado con
los ~14 meses de datos a 15 min (desde el 01/10/2025). Las referencias van numeradas en
[§5](#5-referencias). Lo que no he podido comprobar en la fuente va marcado como
**(sin verificar)**.

## 1. Resumen

1. El punto de partida estándar en EPF es **LEAR** (ARX con LASSO, 24 regresiones, una por
   hora) frente a un **ingenuo de día similar**; es barato, robusto y reproducible con
   `epftoolbox` [1][2].
2. En el benchmark abierto de Lago et al., una **DNN** (MLP con hiperparámetros por TPE)
   supera a LEAR en los 5 mercados, pero cuesta hasta ~100 veces más cómputo [1][3].
3. Promediar LEAR entrenado con **varias ventanas de calibrado** (cortas de 56–84 días y
   largas de 2–4 años) es más robusto que elegir una ventana a priori [1][4].
4. La **transformación asinh** (estabilizar varianza) es la opción por defecto: aguanta
   precios cero y negativos, que en España ya existen [1][5].
5. **Gradient boosting** (LightGBM) gana en algunos estudios con ventanas cortas [9], pero no
   extrapola fuera del rango de entrenamiento: en Francia fue peor que el ingenuo en
   2021–2022 (rMAE 1,21 en todo el periodo) y solo aportó dentro de un ensemble [10].
6. Para **15 min** casi no hay literatura del day-ahead: el único precedente concreto es
   [10], que predice el nivel horario y luego la **desviación de cada cuarto respecto a la
   media de su hora** con un Lasso entrenado solo con datos de 15 min. Bajó el error de la
   forma un 27% y el rMAE de 0,83 a 0,81.
7. **Probabilístico**: lo más barato y competitivo es posprocesar LEAR (conformal, QRA,
   IDR); LEAR + posproceso igualó o batió a la DDNN-JSU en Alemania y España [6][7][8].
8. **Foundation models** (Chronos, TimesFM, Moirai) en zero-shot quedan a la par de modelos
   simples, no por encima [11]; solo TabPFN batió de forma consistente a los benchmarks [12].
9. LSTM/TCN/Transformer: en lo revisado no hay evidencia de que superen a DNN+LEAR en
   day-ahead; NBEATSx mejora "hasta un 5%" frente a métodos establecidos [13]. Baja prioridad.
10. La fuga más habitual es usar previsiones publicadas **después** del cierre de las 12:00
    de D-1 (p. ej. eólica/solar del TSO en ENTSO-E): en [10] inflaba el MAE un 8%.

## 2. Tabla de modelos

"Cabe en Actions" = recalibrado diario en un runner gratuito de GitHub Actions (límite de
6 h por job; estimación cualitativa, **sin verificar** con medición propia).

| Modelo | Idea | Datos que necesita | Coste / ¿cabe en Actions? | Resultado publicado |
|---|---|---|---|---|
| Ingenuo día similar | Misma hora 1 semana antes (lun, sáb, dom) o 1 día antes (resto) | Solo precios | Nulo · sí | Denominador del rMAE [1] |
| LEAR | ARX lineal, 247 entradas (precios D-1, D-2, D-3, D-7; 2 previsiones exógenas de D, D-1, D-7; dummies de día), asinh, λ por LARS+AIC, recalibrado diario | Precios + previsiones de demanda y renovables | Bajo (segundos por día y ventana) · sí | Mejor rMAE individual 0,43–0,65 según mercado [1] |
| LEAR-ens / WAW | Media (o media ponderada por error reciente) de LEAR con ventanas 56, 84, 1092, 1456 días | Igual | 4× LEAR · sí | LEAR-ens significativamente mejor que cada LEAR [1]; ventanas promediadas, más robustas [4] |
| DNN (epftoolbox) | MLP de 4 capas, 24 salidas, hiperparámetros y variables por TPE (1.500 iter.), ensemble de 4 | Igual | Búsqueda ~1 día en portátil (una vez); reentreno diario · justo | Mejor rMAE individual 0,40–0,60; DNN-ens mejor que todos en GW test [1] |
| LightGBM | Árboles boosting sobre retardos + regresores | Igual | Bajo–medio · sí | Mejor en Grecia/Bélgica/Irlanda con ventanas de 45–60 días [9]; rMAE 1,21 en FR 2021–26 por la crisis, mejor en ensemble desde 2023 [10] |
| Ensemble (mediana) | Mediana de LEAR + árboles | Igual | Suma de las partes · sí | Mejor modelo en FR cada año 2023–2025 [10] |
| Forma intrahoraria | Lasso sobre la desviación de cada cuarto frente a la media de su hora | Precios 15 min + previsiones con resolución subhoraria | Muy bajo · sí | Error de forma de 7,6 a 5,5 EUR/MWh (−27%) en FR [10] |
| LEAR + conformal / QRA / IDR | Cuantiles a partir de errores pasados de LEAR | Previsiones puntuales pasadas | Bajo · sí | LEAR-Ave con mejor CRPS que DDNN-JSU (DE 2021: 3,97 vs 5,40) [8] |
| DDNN-JSU | Red con salida de distribución Johnson SU | Igual | Medio–alto · justo | Supera a LASSO y a DNN+QRA en Alemania [7] |
| NBEATSx | Red de expansión de base con exógenas | Igual | Alto (GPU recomendable) · dudoso | "Hasta un 5%" mejor que métodos establecidos [13] |
| Foundation models zero-shot | Chronos, TimesFM, Moirai, TabPFN | Solo serie (TabPFN admite exógenas) | Inferencia CPU posible; pesos grandes · dudoso | A la par de MSTL [11]; TabPFN −12% CRPS en ES frente a DDNN-JSU [12] |

## 3. Orden recomendado para este repo

Cada paso es un PR de Modeling revisado por el Critic. Los pasos 1–3 solo necesitan OMIE.

1. **Ingenuo** horario y a 15 min (mismo cuarto, D-1 o D-7 con la regla de día similar).
   Es el denominador del rMAE en todo lo demás [1].
2. **Backtest + métricas** según §4. Sin esto no hay forma de saber si algo gana.
3. **LEAR horario solo con precios** (sin exógenas todavía), asinh y ensemble de ventanas
   56/84/728/1456 días, recalibrado diario [1][4]. Objetivo horario tras el 01/10/2025: la
   media de los 4 cuartos [10].
4. **Forma intrahoraria** (`intrahour.py`) como en [10]: Lasso sobre la desviación del
   cuarto frente a la media horaria, con posición en la hora, desviación del mismo cuarto
   en D-1 y su media de 7 y 28 días, y la pendiente de la previsión horaria alrededor de la
   hora. Comparar contra "repetir la hora en los 4 cuartos" y contra "perfil medio de los
   últimos 28 días". Reentreno semanal.
5. **LEAR con exógenas** a medida que Data entregue ESIOS/ENTSO-E/Open-Meteo con
   `published_at_utc`: demanda prevista, eólica y solar previstas, y más tarde coste del gas.
   Cada variable, con su test de no-fuga.
6. **Intervalos**: conformal por cuarto con errores de los últimos 60 días [10], y QRA/IDR
   sobre LEAR [6][8]. Barato y útil para el informe diario.
7. **LightGBM + ensemble por mediana** con LEAR. Ojo a 2022 (y al mecanismo ibérico de tope
   al gas, 2022–2023, **sin verificar** fechas): probar objetivo normalizado o reportar
   también desde 2023 [10].
8. **DNN de epftoolbox** como el modelo "fuerte" de la literatura [1]. Búsqueda de
   hiperparámetros una vez, en local, sobre un periodo de validación anterior al test;
   en Actions solo reentreno (semanal si el diario no cabe).
9. Opcionales, solo si sobra tiempo: DDNN-JSU [7], TabPFN [12], NBEATSx [13]. No recomiendo
   LSTM: no he encontrado en lo revisado un resultado que justifique su coste frente a DNN.

## 4. Protocolo de backtest y trampas a vigilar

**Protocolo**

- Corte de información: 12:00 CET de D-1. Toda variable se pide "a fecha de" ese corte.
- Ventana rodante con **recalibrado diario** para LEAR [1][3]; semanal es aceptable para la
  forma intrahoraria y para modelos caros, si se documenta.
- **Test de al menos 1 año, idealmente 2** [1][3]. Propuesta: validación 2023 (para elegir
  hiperparámetros) y test horario desde 2024-01-01 hasta hoy, con tabla por año (incluido
  2022 como prueba de estrés, fuera de la selección).
- Test a 15 min: desde el fin del primer entrenamiento de la forma (p. ej. 2025-12-01, tras
  ~8 semanas) hasta hoy. Es menos de un año: reportarlo como tal.
- Métricas: MAE, RMSE, **rMAE frente al ingenuo** (métrica principal) [1][3]; sMAPE solo
  como complemento (inestable con precios cerca de 0). A 15 min, además, MAE de la forma
  (desviación respecto a la media horaria) [10].
- **Diebold–Mariano** sobre la pérdida media diaria (los errores de un mismo día están
  correlacionados) [10], o Giacomini–White multivariante como en [1]. Mismas fechas y
  cuartos para todos los modelos.
- Intervalos: cobertura empírica, anchura y Winkler/CRPS, no solo la nominal [8][10].
- Cada resultado en `results/` con commit, periodo y configuración.

**Trampas (lista para el Critic)**

1. Previsiones de eólica/solar/demanda para D publicadas **después** de las 12:00 de D-1
   (en FR, la eólica/solar del TSO sale ~16:15) [10]. Para ESIOS la hora real de
   publicación de cada indicador está **sin verificar**: tarea de Data.
2. Usar valores reales de D (generación, demanda, temperatura observada) en vez de
   previsiones; los reales solo con retardo ≥ D-1 completo publicado antes del corte.
3. Escaladores, medianas/MAD de la asinh o λ ajustados con datos del test.
4. Elegir hiperparámetros, ventanas o variables mirando el periodo de test [1].
5. Retardos mal alineados en UTC/hora local y días de 23/25 horas (92/100 cuartos).
6. Variables centradas que miran a D+1 (p. ej. pendiente en la última hora del día) [10].
7. Precio horario mal construido tras el paso a 15 min (en ENTSO-E la consulta horaria
   devolvía el primer cuarto, no la media) [10].
8. Comparar modelos sobre periodos o cuartos distintos, o quitar días difíciles.
9. Foundation models preentrenados con datos que incluyen el periodo de test [12].

## 5. Referencias

1. Lago, Marcjasz, De Schutter, Weron (2021). Forecasting day-ahead electricity prices: A
   review of state-of-the-art algorithms, best practices and an open-access benchmark.
   *Applied Energy* 293. https://arxiv.org/abs/2008.08004 · código:
   https://github.com/jeslago/epftoolbox
2. Weron (2014). Electricity price forecasting: A review of the state-of-the-art with a look
   into the future. *IJF* 30(4). https://ideas.repec.org/p/wuu/wpaper/hsc1407.html
3. Jędrzejewski, Lago, Marcjasz, Weron (2022). Electricity price forecasting: The dawn of
   machine learning. *IEEE Power & Energy Magazine*. https://arxiv.org/abs/2204.00883
4. Marcjasz, Serafin, Weron (2018). Selection of calibration windows for day-ahead
   electricity price forecasting. *Energies* 11(9). https://www.mdpi.com/1996-1073/11/9/2364
5. Uniejewski, Weron, Ziel (2018). Variance stabilizing transformations for electricity spot
   price forecasting. *IEEE Trans. Power Systems*.
   https://econpapers.repec.org/RePEc:wuu:wpaper:hsc1701 (ver también la actualización para
   periodos volátiles: https://arxiv.org/abs/2511.13603, no leída en detalle)
6. Nowotarski, Weron (2015). Computing electricity spot price prediction intervals using
   quantile regression and forecast averaging. *Computational Statistics* 30.
   https://link.springer.com/article/10.1007/s00180-014-0523-0
7. Marcjasz, Narajewski, Weron, Ziel (2023). Distributional neural networks for electricity
   price forecasting. *Energy Economics* 125. https://arxiv.org/abs/2207.02832
8. Lipiecki, Uniejewski, Weron (2024). Postprocessing of point predictions for probabilistic
   forecasting of day-ahead electricity prices: The benefits of using isotonic
   distributional regression. https://arxiv.org/abs/2404.02270 (incluye España)
9. Michalakopoulos et al. (2025). Data-driven day ahead market prices forecasting: A focus on
   short training set windows. https://arxiv.org/abs/2506.10536
10. Baptiste251001 (2026). French day-ahead electricity price forecasting (repositorio, no
    revisado por pares). https://github.com/Baptiste251001/fr-day-ahead-price-forecasting
11. Hornek, Sartipi, Tchappi, Fridgen (2025). Benchmarking pre-trained time series models for
    electricity price forecasting. https://arxiv.org/abs/2506.08113
12. Lipiecki, Weron (2026, año sin confirmar). Foundation models for electricity price
    forecasting and battery arbitrage. https://arxiv.org/abs/2609.00089 (incluye España)
13. Olivares, Challu, Marcjasz, Weron, Dubrawski (2023). Neural basis expansion analysis with
    exogenous variables: Forecasting electricity prices with NBEATSx. *IJF* 39(2).
    https://arxiv.org/abs/2104.05522
14. Kath, Ziel (2018). The value of forecasts: Quantifying the economic gains of accurate
    quarter-hourly electricity price forecasts. https://arxiv.org/abs/1811.08604 (intradía
    alemán a 15 min; usa el valor horario en cada cuarto, sin modelo de forma)

No he podido leer Ziel y Weron (2018) en esta revisión; queda pendiente si surge la duda
univariante frente a multivariante (24 modelos frente a uno).
