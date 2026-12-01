# Repositorio de laboratorio 3

## MLflow y evaluación de NovaDistribuidora

Desde la raíz, inicia MLflow en una terminal con el ambiente `lab03`.

```bash
lab03/bin/python -m mlflow server --host 127.0.0.1 --port 5000 --workers 1 \
  --backend-store-uri sqlite:///mlflow.db --artifacts-destination ./mlartifacts
```

El `.env` local debe contener `MLFLOW_TRACKING_URI=http://127.0.0.1:5000`, `DATA_DIR=datos`, `OPENROUTER_MODEL` y `OPENROUTER_API_KEY`. El servidor de la API se ejecuta con `lab03/bin/python -m uvicorn app.main:app --port 8000`. Las consultas a la API generan trazas en el experimento `Default`. El evaluador usa el mismo flujo de pedidos y registra una ejecución por invocación en `NovaDistribuidora - Evaluacion`.

### Comparación de la muestra fija

Los siguientes comandos consumen hasta 15 solicitudes gratuitas cada uno. Ejecútalos en secuencia, cuando la cuota permita las 30 llamadas y estén disponibles las variantes gratuitas. El evaluador reserva 3,1 segundos entre comienzos de casos rápidos y el intérprete usa cero reintentos, sin fallback.

```bash
lab03/bin/python -m evaluacion.evaluar --modelo nvidia/nemotron-3.5-super-vl:free
lab03/bin/python -m evaluacion.evaluar --modelo liquid/lfm-3-1.7b:free
```

Sin `--ids` ni `--todos` se usa `evaluacion/muestra.json`. Puedes indicar `--ids D079 D082` para una muestra distinta o `--todos` para procesar los 89 casos cuando haya cuota. Cada ejecución guarda sus parámetros, calificaciones, respuestas esperadas y obtenidas, y errores en `evidencia/evaluacion-<run_id>.json`. MLflow conserva el mismo informe como artefacto.

### Criterios

- La exactitud global exige coincidencia de estado, líneas completas, total, fecha, sustituciones, pendientes y motivos de revisión. Para los pendientes se comparan el motivo y las opciones. Las colecciones se comparan sin importar el orden y conservando duplicados. Los importes se comparan con `Decimal` y las fechas como fechas ISO.
- El texto de los pendientes se compara literalmente y por separado como una colección sin orden. El informe conserva ambos textos y los campos semánticos. La tasa textual entre casos con pendientes usa cualquier caso con pendientes esperados u obtenidos.
- Los fallos sin respuesta son incorrectos en todas las calificaciones y permanecen en el denominador. Se mide la latencia de cada intento y se reportan la media y el p95 por interpolación lineal.
- Los tokens y el costo provienen de la respuesta de OpenRouter. Un valor desconocido aparece como `null`. La suma de valores conocidos y la cantidad de casos sin ese dato se reportan por separado.
