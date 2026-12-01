# NovaDistribuidora · Laboratorio 3

La API convierte uno o varios mensajes de WhatsApp, incluidos audios ya transcritos, en una propuesta de pedido mayorista. Devuelve cantidades, precios, descuentos, total en quetzales, fecha de entrega y un mensaje para el cliente. Si un pedido necesita revisión humana, indica los motivos y los productos pendientes.

FastAPI valida la solicitud. LangChain usa OpenRouter para extraer operaciones de pedido con un esquema Pydantic. Python aplica el catálogo y las políticas comerciales de forma determinista. MLflow registra trazas y evaluaciones. [Decisiones y resultados](DECISIONES.md)

## Requisitos y configuración

- Docker Engine con Docker Compose y acceso a Internet para descargar imágenes y consultar OpenRouter. El evaluador y las pruebas se ejecutan en el host con Python 3.14.4.
- Coloca los cinco archivos docentes en `datos/`: `productos.parquet`, `sinonimos.parquet`, `precios_escala.parquet`, `clientes.parquet` e `historial_pedidos.parquet`. Compose monta la carpeta en modo solo lectura. `DATA_DIR` permite indicar otra ruta del host. Para evaluar, coloca también `mensajes_dev.jsonl` en `ejemplos/`.
- Crea `.env` a partir de `.env.example` con `test -e .env || cp .env.example .env` desde la raíz. Configura `OPENROUTER_API_KEY` con una clave de tu propia cuenta y conserva `OPENROUTER_MODEL=nvidia/nemotron-3.5-super-vl:free`. Git ignora `.env`. [Claves de OpenRouter](https://openrouter.ai/keys)

Las variantes `:free` funcionan sin comprar créditos. OpenRouter publica un límite de 50 solicitudes diarias por cuenta sin recarga y 20 por minuto para los modelos gratuitos. Consulta la cuota actual de tu cuenta antes de evaluar. Los intentos fallidos pueden consumir cuota y la disponibilidad depende del proveedor. La aplicación exige el sufijo `:free`, fija en cero los precios máximos de entrada, salida y solicitud y deshabilita los reintentos automáticos y el fallback. [Modelos gratuitos y límites de OpenRouter](https://openrouter.ai/collections/free-models/)

## Ejecutar con Docker Compose

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps
curl -sS http://127.0.0.1:8000/health
```

La API está en `http://127.0.0.1:8000`. MLflow está en `http://127.0.0.1:5000` y la API lo consulta internamente en `http://mlflow:5000`. Ambos puertos deben estar libres en el host. `GET /health` responde HTTP 200 con `{"estado":"ok"}` o con `estado: degradado` y un `motivo`. El chequeo verifica la configuración local de OpenRouter sin consumir cuota. Durante la inicialización del volumen de MLflow o una interrupción, la API sigue interpretando pedidos y reporta `ok` cuando MLflow está disponible.

`docker compose down` detiene los servicios y conserva SQLite y los artefactos en el volumen `mlflow-data`.

## Usar la API

`POST /v1/pedidos/interpretar` recibe el ID de cliente, la hora local de Guatemala del último mensaje y la lista de mensajes en orden cronológico. Este ejemplo puede consumir una solicitud gratuita.

```bash
curl -sS http://127.0.0.1:8000/v1/pedidos/interpretar \
  -H 'Content-Type: application/json' \
  -d '{"cliente_id":"C001","fecha_hora":"2026-11-23T15:20","mensajes":["Buenas, mándeme 2 fardos de kola 600"]}'
```

| HTTP | Resultado |
| --- | --- |
| 200 | Propuesta con estado `confirmado`, `requiere_revision` o `fuera_de_alcance`. Incluye `cliente_id`, `lineas`, `total`, `fecha_entrega`, `sustituciones`, `pendientes`, `motivos_revision` y `mensaje_cliente`. |
| 404 | Cliente desconocido. |
| 422 | Solicitud inválida. La fecha debe usar `AAAA-MM-DDTHH:MM` y debe haber al menos un mensaje con texto. |
| 502, 503, 504 | Respuesta del intérprete inválida, servicio no disponible o tiempo de espera agotado, respectivamente. |

Las respuestas 404 y 422 se generan antes de llamar al modelo. Las fechas de entrega usan `AAAA-MM-DD` o `null` si no corresponde.

## Pruebas y evaluación

Desde la raíz, activa el ambiente local `lab03`. En una copia nueva puedes crearlo con `python3.14 -m venv lab03` e instalar `requirements.txt`. Las pruebas buscan los Parquet en `datos/` y simulan el proveedor.

```bash
source lab03/bin/activate
python -m pip install -r requirements.txt
python -m pytest
```

Con MLflow de Compose activo, conserva `MLFLOW_TRACKING_URI=http://127.0.0.1:5000` en el `.env` del host y ejecuta los modelos en secuencia. Cada comando intenta hasta 15 casos de la [muestra fija](evaluacion/muestra.json), incluidos los [cinco casos propios](evaluacion/mensajes_propios.jsonl). El evaluador se detiene ante un HTTP 503 del flujo de pedidos.

```bash
python -m evaluacion.evaluar --modelo nvidia/nemotron-3.5-super-vl:free
python -m evaluacion.evaluar --modelo liquid/lfm-3-1.7b:free
```

Usa `--ids D079 D082` para seleccionar casos en orden o `--todos` para los 89 casos si la cuota lo permite. Para reproducir la ampliación de NVIDIA en Bash, pasa los IDs de [su muestra](evaluacion/muestra_ampliada_nvidia.json):

```bash
mapfile -t ids < <(python -c 'import json; from pathlib import Path; print(*[caso["id"] for caso in json.loads(Path("evaluacion/muestra_ampliada_nvidia.json").read_text())["casos"]], sep="\n")')
python -m evaluacion.evaluar --modelo nvidia/nemotron-3.5-super-vl:free --ids "${ids[@]}"
```

Cada ejecución guarda un JSON en `evidencia/evaluacion-<run_id>.json` y registra métricas y el informe en el experimento `NovaDistribuidora - Evaluacion`. Las trazas aparecen en `Default`. Revisa el contenido de los nuevos informes antes de compartirlos.

Para ejecutar la API sin Compose, usa `python -m uvicorn app.main:app --port 8000` con los datos y el `.env` configurados. Si también ejecutas MLflow sin Compose, inicia `python -m mlflow server --host 127.0.0.1 --port 5000 --workers 1 --backend-store-uri sqlite:///mlflow.db --artifacts-destination ./mlartifacts` en otra terminal.

## Evidencias

- [Comparación de modelos y ejecuciones originales](evidencia/comparacion.md).
- [Evaluación ampliada](evidencia/evaluacion-ampliada-nvidia.md) y [consolidado de NVIDIA](evidencia/evaluacion-nvidia-consolidada.json).
- [Validación en Docker y recuperación de MLflow](evidencia/docker-validacion.md).
- Capturas de MLflow de las ejecuciones originales y del despliegue. [Listado de trazas](evidencia/mlflow-trazas.png) · [Detalle](evidencia/mlflow-detalle-traza.png) · [Evaluaciones](evidencia/mlflow-ejecuciones.png) · [Evaluación ampliada](evidencia/mlflow-evaluacion-ampliada.png) · [Traza desde Docker](evidencia/docker-mlflow-traza.png)

Un volumen nuevo de MLflow muestra las trazas y ejecuciones que se registren allí. Para consultar las ejecuciones históricas, utiliza los informes y las capturas del repositorio.
