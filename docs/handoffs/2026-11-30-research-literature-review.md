# research · literature-review · 2026-11-30

**Estado:** terminado
**Rama / PR:** `claude/project-thread-cn55mg` (rama impuesta por la sesión) · ver PR

## Qué hice

- `docs/research/literature-review.md`: resumen, tabla de modelos, orden recomendado,
  protocolo de backtest con lista de trampas para el Critic, y 14 referencias con enlace.
- Dos líneas añadidas al final de `docs/decisions.md` (orden de modelos y un pendiente).

## Qué verifiqué con datos reales

- Nada con datos de OMIE: es una revisión bibliográfica. Las cifras citadas salen de las
  fuentes; las que no pude confirmar van marcadas "sin verificar" en el documento.

## Qué queda / riesgos

- Partes de [1] y [8] se leyeron a través de resúmenes de la herramienta de lectura (las
  tablas finales se cortaban); las cifras de rMAE de Lago et al. conviene contrastarlas con
  el PDF si se van a citar en el README.
- No leí Ziel y Weron (2018) ni el detalle de arXiv 2511.13603 (transformaciones en
  periodos volátiles).
- Fechas del mecanismo ibérico (tope al gas) y primeros precios negativos en España: sin
  verificar; comprobar en los datos.

## Pido a otros

- **Data:** verificar y anotar en `docs/decisions.md` la hora de publicación de cada
  previsión de ESIOS para D (demanda, eólica, solar), y si hay previsiones a 15 min.
- **Modeling:** seguir el orden de §3; objetivo horario tras el 01/10/2025 = media de los
  4 cuartos.
- **Critic:** usar la lista de trampas de §4 junto con la skill `leakage-audit`.

## Cómo reproducir

```bash
# Solo documentación; leer docs/research/literature-review.md
```
