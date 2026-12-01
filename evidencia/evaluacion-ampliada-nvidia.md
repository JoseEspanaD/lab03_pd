# Evaluación ampliada de NVIDIA

Variante evaluada: `nvidia/nemotron-3.5-super-vl:free`. La [muestra ampliada](../evaluacion/muestra_ampliada_nvidia.json) se fijó antes de enviar solicitudes. Incluye exclusivamente casos docentes distintos de los usados por NVIDIA en la muestra formal original y en las validaciones preliminares.

**Cuota gratuita:** 25/50 antes y 10/50 después. Se realizaron 15 llamadas adicionales con la variante gratuita, sin reintentos automáticos ni fallback.

## Ejecución ampliada por caso

| ID | Tipo | Resultado |
|---|---|---|
| D032 | `agotado` | Correcto |
| D053 | `audio` | Correcto |
| D039 | `no_existe` | Incorrecto |
| D040 | `habitual` | Incorrecto |
| D076 | `varios_mensajes` | Correcto |
| D084 | `unidades` | Correcto |
| D080 | `varios_mensajes` | Correcto |
| D066 | `fuera_de_alcance` | Correcto |
| D065 | `unidades` | Correcto |
| D027 | `agotado` | Correcto |
| D023 | `credito` | Correcto |
| D047 | `varios_mensajes` | Correcto |
| D070 | `correccion` | Incorrecto |
| D074 | `unidades` | Correcto |
| D028 | `ambiguo` | Correcto |

## Métricas de NVIDIA

| Métrica | Original | Ampliada | Consolidada |
|---|---:|---:|---:|
| Casos intentados | 15 | 15 | 30 |
| Respuestas | 15 | 15 | 30 |
| Fallos de solicitud | 0 | 0 | 0 |
| Estado | 15/15 (100,0 %) | 13/15 (86,7 %) | 28/30 (93,3 %) |
| Líneas | 15/15 (100,0 %) | 12/15 (80,0 %) | 27/30 (90,0 %) |
| Total | 15/15 (100,0 %) | 12/15 (80,0 %) | 27/30 (90,0 %) |
| Fecha de entrega | 15/15 (100,0 %) | 15/15 (100,0 %) | 30/30 (100,0 %) |
| Sustituciones | 15/15 (100,0 %) | 15/15 (100,0 %) | 30/30 (100,0 %) |
| Pendientes (motivo y opciones) | 15/15 (100,0 %) | 12/15 (80,0 %) | 27/30 (90,0 %) |
| Motivos de revisión | 15/15 (100,0 %) | 12/15 (80,0 %) | 27/30 (90,0 %) |
| **Exactitud global** | 15/15 (100,0 %) | 12/15 (80,0 %) | 27/30 (90,0 %) |
| Coincidencia textual de pendientes (todos) | 15/15 (100,0 %) | 11/15 (73,3 %) | 26/30 (86,7 %) |
| Coincidencia textual entre casos con pendientes | 2/2 (100,0 %) | 2/6 (33,3 %) | 4/8 (50,0 %) |
| Latencia media | 17,869 s | 13,573 s | 15,721 s |
| Latencia p95 | 43,267 s | 19,492 s | 25,469 s |
| Tokens de entrada | 59.331 | 59.229 | 118.560 |
| Tokens de salida | 23.738 | 23.865 | 47.603 |
| Costo reportado | USD 0,00 | USD 0,00 | USD 0,00 |

La exactitud global usa los criterios originales. Las discrepancias de texto en pendientes se cuentan por separado. Los fallos se incluyen en el denominador. Las latencias se calculan por intento y el p95 por interpolación lineal. Los tokens y costos desconocidos se mantienen separados de los valores reportados.

## Evidencia

- [Resultado detallado de la ejecución ampliada](evaluacion-d5d60e10afa04a39be04929fdf47283b.json).
- [Consolidado por identificador de NVIDIA](evaluacion-nvidia-consolidada.json).
- [Métricas del nuevo run en MLflow](http://127.0.0.1:5000/#/experiments/1/runs/d5d60e10afa04a39be04929fdf47283b) y [captura de la interfaz](mlflow-evaluacion-ampliada.png).

## Errores y limitaciones

- **D039:** omitió el pendiente por las velas inexistentes y duplicó la operación de cinco unidades de L06. Confirmó un pedido que requería revisión y elevó el total de Q1.341 a Q2.187.
- **D040:** interpretó dos unidades de L06 como sueltas y el motor las dejó pendientes por cantidad no convertible. El total bajó de Q1.824 a Q1.464. El motivo esperado de crédito excedido se conservó.
- **D070:** dejó pendientes las seis unidades de S05 después de la corrección de cantidad. El pedido pasó a revisión y el total bajó de Q3.070,56 a Q2.782,56.
- **D027:** coincidieron el motivo y la opción del pendiente. El texto «dulcitas chocolate» difirió de «Galletas Dulcitas Chocolate», por lo que el caso conservó su calificación global y perdió la coincidencia literal.

La ampliación es una selección por cobertura con un intento por caso. El consolidado combina 25 casos docentes de los 84 publicados y cinco casos propios. Las tasas y latencias describen estas dos tandas concretas. La comparación con Liquid se limita a los ocho casos comunes de la evaluación inicial. Los informes omiten los identificadores de cliente de las respuestas y conservan las referencias y calificaciones originales.

MLflow conservó 15 entradas de trazas para la ampliación. El detalle de una de ellas quedó incompleto tras un timeout de exportación. El informe de la ejecución y sus métricas conservan los 15 resultados.
