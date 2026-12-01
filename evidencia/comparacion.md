# Comparación de modelos gratuitos

Evaluación del 30 de noviembre de 2026 con `nvidia/nemotron-3.5-super-vl:free` y `liquid/lfm-3-1.7b:free`, en ese orden. Se configuró para ambos la misma [muestra fija](../evaluacion/muestra.json), el mismo intérprete y el mismo motor de negocio. Cada caso iniciado se solicitó una vez, sin reintentos ni fallback.

La muestra contiene 10 casos docentes y cinco propios. Se eligió para respetar la cuota gratuita y cubrir tipos de pedidos distintos. Quedaron fuera 74 de los 84 casos publicados, por lo que las tasas describen únicamente esta muestra. La latencia refleja una ejecución por caso en dos tandas secuenciales y puede variar con la carga del proveedor.

La exactitud global exige coincidencia en estado, líneas completas, total, fecha, sustituciones, pendientes y motivos de revisión. Para pendientes se cotejan los motivos y las opciones. Su texto se compara literalmente por separado. La latencia se mide desde que el flujo empieza a procesar el caso hasta que produce la respuesta y se excluyen las esperas entre casos. El p95 usa interpolación lineal. Tokens y costos provienen de los metadatos reportados por OpenRouter.

## Resultados por ejecución

| Métrica | NVIDIA | Liquid |
|---|---:|---:|
| Casos evaluados | 15 | 6 |
| Solicitudes exitosas | 15 | 5 |
| Solicitudes fallidas | 0 | 1 |
| Estado | 15/15 (100,0 %) | 5/6 (83,3 %) |
| Líneas completas | 15/15 (100,0 %) | 4/6 (66,7 %) |
| Total | 15/15 (100,0 %) | 4/6 (66,7 %) |
| Fecha de entrega | 15/15 (100,0 %) | 5/6 (83,3 %) |
| Sustituciones | 15/15 (100,0 %) | 5/6 (83,3 %) |
| Pendientes (motivo y opciones) | 15/15 (100,0 %) | 5/6 (83,3 %) |
| Motivos de revisión | 15/15 (100,0 %) | 5/6 (83,3 %) |
| Exactitud global | 15/15 (100,0 %) | 4/6 (66,7 %) |
| Coincidencia textual de pendientes (todos los casos) | 15/15 (100,0 %) | 5/6 (83,3 %) |
| Coincidencia textual (casos con pendientes) | 2/2 (100,0 %) | — |
| Latencia promedio | 17,869 s | 10,051 s |
| Latencia p95 | 43,267 s | 21,955 s |
| Tokens de entrada | 59.331 | 19.264 (1 sin dato) |
| Tokens de salida | 23.738 | 17.090 (1 sin dato) |
| Costo reportado | USD 0,000000 | USD 0,000000 (1 sin dato) |

Se intentaron 21 solicitudes de las 30 autorizadas. La primera lectura de cuota posterior mostró 28 de 50 disponibles y la confirmación posterior mostró 26 de 50, frente a las 46 iniciales. El incremento de 20 en el contador de cuota y los 21 intentos del evaluador son mediciones distintas. OpenRouter reportó USD 0 en las 20 respuestas con metadatos y USD 0 de uso diario en la consulta final de la clave. La solicitud fallida quedó sin dato de costo ni tokens.

## Diferencias y selección

- **D025, pedido habitual con eliminación.** Liquid conservó tres unidades de A11 (sal Pacífico). El total obtenido fue Q1.761 frente a Q1.536 esperado. El estado y la fecha coincidieron.
- **D052, pedido con sustitución.** Liquid quedó sin respuesta y el flujo registró HTTP 503, «El intérprete no está disponible». El código es el que devuelve la aplicación. El error original de OpenRouter no se conservó y la consulta posterior mostró cuota disponible. NVIDIA resolvió la sustitución esperada de dos unidades de B10 por B09.
- La ejecución de Liquid terminó en D052. Quedaron sin intentar `D056`, `D073`, `D079`, `D082` y `P001` a `P005`. El fallo figura en todos los denominadores de esa ejecución. En los seis casos comunes no hubo pendientes esperados ni obtenidos, por lo que para Liquid la tasa textual condicionada a pendientes queda sin dato.
- NVIDIA acertó los 15 casos, con un caso de latencia alta. D073 tardó 78,612 s.

**Modelo recomendado: `nvidia/nemotron-3.5-super-vl:free`.** En los mismos seis casos intentados, NVIDIA obtuvo 6/6 de exactitud global y Liquid obtuvo 4/6. NVIDIA promedió 9,293 s (p95 de 18,969 s) y Liquid 10,051 s (p95 de 21,955 s) en ese tramo, incluido el intento fallido de Liquid. Los promedios de la tabla corresponden a ejecuciones de distinto tamaño y cobertura. Se conserva la configuración inicial de NVIDIA.

## Evidencia

- [Resultados de NVIDIA](evaluacion-274c889ec2a84da4bb0d88579e4c98ee.json).
- [Resultados parciales de Liquid](evaluacion-d444935c0456492b89e97f41c1768d03.json).
- MLflow conserva ambas ejecuciones con sus métricas y artefactos y 21 trazas de pedidos, 20 exitosas y una con error. Liquid quedó etiquetada como evaluación interrumpida.

Los JSON de este directorio omiten el identificador de cliente de las respuestas obtenidas. Las referencias, las calificaciones, el resto de las respuestas y los metadatos de consumo se conservan.

Para completar las capturas, abre estas pantallas en el servidor local de MLflow:

1. [Listado de trazas](http://127.0.0.1:5000/#/experiments/0/traces). Ubica la fila de `interpretar_pedido` cuya vista previa contiene «2 fardos de kola norte 600». Guarda la imagen como `evidencia/mlflow-trazas.png`.
2. [Traza de D079](http://127.0.0.1:5000/#/experiments/0/traces/tr-64d211c86775b7226a8196ca74fc18f9). Selecciona el span `interpretar_pedido` y muestra sus entradas, salidas y atributos de modelo, latencia, tokens y costo. Guarda la imagen como `evidencia/mlflow-detalle-traza.png`.
3. [Ejecuciones de evaluación](http://127.0.0.1:5000/#/experiments/1/runs). Selecciona las dos ejecuciones, pulsa **Compare** y muestra la tabla **Metrics**. Guarda la imagen como `evidencia/mlflow-ejecuciones.png`.
