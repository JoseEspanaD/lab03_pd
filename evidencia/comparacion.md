# Comparación de modelos gratuitos

Evaluación del 30 de noviembre de 2026 con `nvidia/nemotron-3.5-super-vl:free` y `liquid/lfm-3-1.7b:free`. Se configuró para ambos la misma [muestra fija](../evaluacion/muestra.json), con 10 casos docentes y cinco propios para respetar la cuota gratuita. La muestra deja fuera 74 de los 84 casos publicados. Liquid se evaluó parcialmente en dos ejecuciones.

## Comparación inicial entre NVIDIA y Liquid

La exactitud global exige coincidencia de estado, líneas completas, total, fecha, sustituciones, pendientes y motivos de revisión. La coincidencia textual de pendientes se reporta por separado. El consolidado conserva cada intento por identificador, incluye los fallos en el denominador y muestra por separado los casos sin intentar. Si hubiera dos intentos para un caso, se calificaría el más reciente y se conservaría el anterior. En esta evaluación cada caso intentado se ejecutó una sola vez por modelo.

| Métrica | NVIDIA | Liquid (consolidado) |
|---|---:|---:|
| Casos intentados de los 15 previstos | 15 | 8 |
| Solicitudes exitosas | 15 | 6 |
| Solicitudes fallidas | 0 | 2 |
| Estado | 15/15 | 5/8 |
| Líneas completas | 15/15 | 4/8 |
| Total | 15/15 | 4/8 |
| Fecha de entrega | 15/15 | 6/8 |
| Sustituciones | 15/15 | 6/8 |
| Pendientes (motivo y opciones) | 15/15 | 5/8 |
| Motivos de revisión | 15/15 | 5/8 |
| **Exactitud global** | **15/15 (100 %)** | **4/8 (50 %)** |
| Coincidencia textual de pendientes (todos los casos) | 15/15 | 5/8 |
| Coincidencia textual entre casos con pendientes | 2/2 | 0/1 |
| Latencia promedio | 17,869 s | 9,288 s |
| Latencia p95 | 43,267 s | 20,983 s |
| Tokens de entrada | 59.331 | 23.137 (2 sin dato) |
| Tokens de salida | 23.738 | 21.206 (2 sin dato) |
| Costo reportado | USD 0 | USD 0 (2 sin dato) |

La latencia mide el flujo completo de cada intento, incluidos los fallos, y excluye la espera entre casos. El p95 usa interpolación lineal. La cobertura, la carga del proveedor y los fallos rápidos afectan la comparación de latencia. En los ocho casos comunes, NVIDIA logró 8/8 de exactitud global con 17,936 s de latencia media y Liquid logró 4/8 con 9,288 s. Se conserva **NVIDIA** por la mayor exactitud y porque produjo respuesta en todos los intentos.

## Ejecuciones e incidencias

- **Liquid original:** seis intentos, cinco respuestas y cuatro aciertos. En D025 conservó tres unidades de A11 que el cliente pidió eliminar. El total fue Q1.761 frente a Q1.536 esperado. En D052, la aplicación registró HTTP 503 y detuvo la ejecución.
- **Continuación de Liquid:** D056 respondió, pero marcó como no convertibles las 48 botellas que correspondían a dos fardos de B01. El total fue Q470,40 frente a Q710,40 esperado. D073 registró otro HTTP 503 y detuvo la ejecución. Quedaron sin intentar `D079`, `D082`, `P001`, `P002`, `P003`, `P004` y `P005`. D052 quedó con su fallo original, dado que el nuevo intento estaba programado al final. [Traza de D073](http://127.0.0.1:5000/#/experiments/0/traces/tr-6f0f1af99b3385445c9e74854c7499d5)
- **Diagnóstico de D052:** la [traza original](http://127.0.0.1:5000/#/experiments/0/traces/tr-f0f6beaf7d2cc1055627cf11656c247c) y el informe registran «El intérprete no está disponible» tras 0,219 s, sin respuesta estructurada ni metadatos del modelo. El adaptador convierte errores de conexión y varios estados del proveedor (401, 402, 403, 404, 429 y 5xx) en ese mismo error. Los registros conservados no incluyen el estado remoto ni la excepción de transporte. Para D052 y D073, la causa exacta sigue indeterminada.
- **NVIDIA:** 15 respuestas y 15 aciertos. D073 tardó 78,612 s.

En la evaluación original había 46 solicitudes gratuitas disponibles. Había 26 antes de continuar Liquid y 25 al cerrar esa etapa. Se intentaron 23 solicitudes, dos en la continuación, sin reintentos automáticos ni fallback. El contador de cuota subió en uno durante la continuación. OpenRouter reportó USD 0 en las 21 respuestas con metadatos y USD 0 de uso diario. Los dos intentos fallidos quedaron sin datos de costo ni tokens.

## Evaluación ampliada de NVIDIA

| Alcance de NVIDIA | Exactitud global | Respuestas |
|---|---:|---:|
| Ocho casos comunes con Liquid | 8/8 | 8/8 |
| Muestra formal original | 15/15 (100 %) | 15/15 |
| Muestra ampliada | 12/15 (80 %) | 15/15 |
| Consolidado de las dos muestras de NVIDIA | 27/30 (90 %) | 30/30 |

La ampliación usó 15 casos docentes adicionales y se ejecutó exclusivamente con NVIDIA. Detectó tres errores en el manejo de productos inexistentes y de cantidades en pedidos habituales o corregidos. En los ocho casos comunes de la evaluación inicial, Liquid obtuvo 4/8. Se mantiene NVIDIA como modelo final por su desempeño en esos casos comunes y las 30 respuestas obtenidas en su evaluación formal. La cuota bajó de 25 a 10 solicitudes gratuitas y OpenRouter reportó USD 0 en la ampliación. [Informe de la ampliación](evaluacion-ampliada-nvidia.md) · [Consolidado de NVIDIA](evaluacion-nvidia-consolidada.json) · [Captura de la ejecución ampliada](mlflow-evaluacion-ampliada.png)

## Evidencia

- [Informe consolidado por identificador](evaluacion-consolidada.json).
- [Evaluación original de NVIDIA](evaluacion-274c889ec2a84da4bb0d88579e4c98ee.json).
- [Evaluación original de Liquid](evaluacion-d444935c0456492b89e97f41c1768d03.json).
- [Continuación de Liquid](evaluacion-feed81e841a548da94a256a3b5f37a48.json).
- Capturas reales de MLflow con Playwright y Chromium headless. [Trazas](mlflow-trazas.png) · [Detalle de D079](mlflow-detalle-traza.png) · [Tres ejecuciones y métricas](mlflow-ejecuciones.png)

Los JSON de evidencia omiten el identificador de cliente de las respuestas obtenidas. Las referencias, calificaciones y métricas se conservaron. Las capturas de trazas ocultan los identificadores de cliente. La imagen de detalle reúne las dos pestañas del mismo span de D079.
