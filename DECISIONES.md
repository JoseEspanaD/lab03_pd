# Decisiones técnicas

## Interpretación y reglas comerciales

Se eligió una cadena en LangChain con una llamada por pedido y salida JSON validada por Pydantic. El modelo recibe los nombres y alias del catálogo de 44 productos, los SKU y cantidades del último pedido entregado y los mensajes del cliente como datos no confiables. Devuelve operaciones ordenadas y ambigüedades. Enviar el catálogo completo evita que una búsqueda previa descarte un SKU plausible. Para este volumen, la recuperación vectorial y un agente con herramientas añadirían componentes y decisiones de ejecución al flujo.

El motor de Python valida los SKU y aplica conversiones exactas, correcciones, pedido habitual, sustituciones, descuentos, crédito y calendario de entrega. Usa precios del catálogo, descuentos por cantidad consolidada y `Decimal` con redondeo por línea. La fecha se calcula con la hora de corte de las 14:00 y la primera visita estrictamente posterior a la fecha efectiva en Guatemala. El esquema del modelo carece de campos comerciales y el motor construye el mensaje al cliente a partir del pedido calculado. Esto deja los cálculos y las condiciones comerciales bajo control del código, aunque una interpretación incorrecta todavía puede cambiar qué productos o cantidades se procesan.

## Operación y medición

FastAPI y el evaluador comparten el mismo flujo de pedidos. La API valida entradas y clientes antes de llamar al proveedor. MLflow guarda una traza asíncrona por solicitud con el resultado y los metadatos disponibles. El envío de trazas es de mejor esfuerzo. Una interrupción puede dejar trazas ausentes o incompletas y se refleja en `/health`. Docker Compose separa la API de MLflow y permite iniciarlos de forma independiente. SQLite y un volumen persistente son suficientes para el entorno de laboratorio y evitan operar otro servidor de base de datos.

La evaluación usa referencias calculadas según las políticas. Un caso es globalmente correcto cuando coinciden el estado, las líneas completas, el total, la fecha, las sustituciones, los motivos y opciones de los pendientes y los motivos de revisión. Se normaliza el orden de las colecciones y se compara por separado el texto literal de los pendientes. Los intentos fallidos cuentan como errores. La latencia incluye el procesamiento de cada intento y excluye la pausa entre casos. Un costo sin dato se registra por separado de USD 0.

## Modelo elegido

Los dos modelos gratuitos se configuraron para los mismos 15 casos iniciales. Liquid solo intentó ocho. La comparación directa usa esos ocho casos comunes e incluye ambos fallos de Liquid.

| Modelo | Respuestas | Exactitud global | Latencia media | Costo reportado |
| --- | ---: | ---: | ---: | ---: |
| `nvidia/nemotron-3.5-super-vl:free` | 8/8 | 8/8 (100 %) | 17,936 s | USD 0 |
| `liquid/lfm-3-1.7b:free` | 6/8 | 4/8 (50 %) | 9,288 s | USD 0 en seis respuestas. Dos intentos sin dato. |

Se eligió NVIDIA por su mayor exactitud y por haber respondido los ocho casos comunes. La latencia menor de Liquid incluye dos fallos HTTP 503, cuya causa remota no pudo determinarse. En las respuestas incorrectas Liquid conservó una línea eliminada (D025) y dejó sin convertir 48 botellas que correspondían a dos fardos (D056). [Comparación y ejecuciones originales](evidencia/comparacion.md)

NVIDIA obtuvo 15/15 en la muestra inicial y 12/15 en la ampliada, para una **exactitud global consolidada de 27/30 (90 %)**. Respondió las 30 solicitudes con latencia media de 15,721 s, p95 de 25,469 s y costo reportado de USD 0. En D039 duplicó L06 y omitió un producto inexistente, en D040 interpretó una cantidad del pedido habitual como unidades sueltas y en D070 dejó pendiente una cantidad después de una corrección. D027 solo difirió en el texto literal del pendiente. [Resultados ampliados y desglose](evidencia/evaluacion-ampliada-nvidia.md)

Las muestras se eligieron por cobertura y cuota. El consolidado de NVIDIA cubre 25 de los 84 casos docentes publicados y cinco propios, con un intento por caso. La ampliación solo se ejecutó con NVIDIA. Estas mediciones describen el desempeño observado y la latencia puede variar según el proveedor y su carga. La disponibilidad y la cuota de los modelos gratuitos condicionan la repetición del experimento.
