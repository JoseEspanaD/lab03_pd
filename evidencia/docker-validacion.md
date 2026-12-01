# Validación de Docker Compose

Validación en Ubuntu/WSL desde `feature/docker`, creada a partir de `main` en `3558898` con el PR #3 integrado.

| Componente | Versión o configuración verificada |
|---|---|
| Docker Engine y cliente | 29.9.2 |
| Docker Compose | 5.6.1 |
| Python de la API y de `lab03` | 3.14.4 |
| MLflow, cliente y servidor | 3.18.0 |
| Python de la imagen oficial de MLflow | 3.11.18 |
| API | Uvicorn en `0.0.0.0:8000` dentro del contenedor, UID 10001 |
| MLflow | `http://mlflow:5000` dentro de Compose, SQLite y artefactos en el volumen `lab03_pd_mlflow-data` |

## Construcción y arranque

```bash
docker compose config --quiet
docker compose build
docker compose up -d mlflow
docker compose up -d
docker compose ps
lab03/bin/python -B -m pytest -q -p no:cacheprovider -o faulthandler_timeout=10
```

Se verificó la configuración efectiva también con `docker compose config --format json` en una tubería que imprimió únicamente resultados de comprobaciones, sin mostrar variables sensibles. La imagen oficial de MLflow se descargó con `docker --config /tmp/lab03-docker-public pull ghcr.io/mlflow/mlflow:v3.18.0` debido a un fallo del gestor de credenciales de Windows desde WSL. La configuración de Docker del usuario quedó intacta. El arranque inicial de MLflow tardó mientras creaba y migraba SQLite y después pasó su healthcheck.

`docker compose ps` mostró `lab03_pd-api-1` y `lab03_pd-mlflow-1` en estado `healthy`, con los puertos 8000 y 5000 publicados en `127.0.0.1`. Se inspeccionó la imagen de la API con `docker run --rm --network none`, sin montajes. En `/app` se encontraron únicamente el código de la aplicación y `requirements.txt`. El directorio `/datos` se incorporó en tiempo de ejecución con un montaje de solo lectura. Se cargaron los cinco Parquet, con 44 productos y 40 clientes. La base y los artefactos locales de las evaluaciones anteriores se mantuvieron en el host.

## Endpoints sin inferencias

| Comprobación | Resultado observado |
|---|---|
| `GET /health` de la API | HTTP 200 con `{"estado":"ok"}` |
| `GET /` y `GET /health` de MLflow | HTTP 200 en ambas rutas |
| `POST /v1/pedidos/interpretar` con un objeto vacío | HTTP 422. La respuesta señaló los campos requeridos. |
| `POST /v1/pedidos/interpretar` con un cliente inexistente | HTTP 404 con `El cliente no existe.` |
| pytest en `lab03` | 84 aprobadas, 0 fallidas y 17 avisos de deprecación de LangSmith |

## Interrupción y recuperación de MLflow

En la primera interrupción, `GET /health` devolvió HTTP 200 y `estado: degradado`, pero una medición tardó 8,046 s y falló el healthcheck. Cuando `mlflow` se detiene, el resolvedor de Docker en WSL espera por el nombre ausente. Se añadió a la API `dns_opt` con `timeout:1` y `attempts:1` en Compose. La API se recreó una vez con `docker compose up -d api` para aplicar esa configuración. Se conservó la traza del primer pedido y se continuó sin repetirlo.

```bash
docker compose stop mlflow
docker compose ps -a
docker compose start mlflow
docker compose ps
```

Con MLflow detenido, el estado degradado llegó en 1,051 s con HTTP 200 y el motivo `MLflow no disponible`. Docker mantuvo la API en estado `healthy`. Después de iniciar MLflow, la API volvió a `{"estado":"ok"}` en la consulta de 0,154 s. Se verificó que el contenedor de la API mantuvo su identificador y hora de arranque entre la interrupción y la recuperación. La traza de A siguió disponible en el volumen y la de C apareció después de la recuperación.

## Pedidos reales y presupuesto

Se verificó por GET la cuota de la misma clave que usa el contenedor y el precio cero del endpoint de NVIDIA Nemotron. Solo se usó `nvidia/nemotron-3.5-super-vl:free`, con cero reintentos y sin fallback. Se hicieron tres solicitudes reales. Las tres devolvieron HTTP 200 y coincidieron con la referencia en todos los campos de exactitud global.

| Fase | Caso | Resultado | Total | Entrega | Latencia HTTP | Evidencia en MLflow |
|---|---|---|---:|---|---:|---|
| A. Antes de la caída | D079 | Confirmado, B01 × 2 y B07 × 3 | Q420,00 | 2026-11-26 | 16,371 s | 3.956 tokens de entrada, 1.970 de salida, USD 0 |
| B. Con MLflow detenido | D006 | Confirmado, A15 × 15 | Q1.728,00 | 2026-12-03 | 8,650 s | Consumo individual sin metadatos de traza durante la caída |
| C. Después de recuperar MLflow | P005 | Confirmado, L02 × 2 y S04 × 2 | Q500,00 | 2026-11-24 | 8,834 s | 3.963 tokens de entrada, 1.024 de salida, USD 0 |

- [Traza de A antes de detener el servicio](http://127.0.0.1:5000/#/experiments/0/traces/tr-2ca5164d374874da69c438ab987f5ac0)
- [Traza de C después de recuperar el servicio](http://127.0.0.1:5000/#/experiments/0/traces/tr-c990e79e2871f4bb4154598d0c773429)

La cuota pasó de **10 a 7 solicitudes restantes**. La primera lectura al terminar mostró ocho y la confirmación posterior por GET mostró siete. El uso diario reportado fue **USD 0** y el costo individual registrado en A y C fue USD 0. La búsqueda de trazas confirmó que el pedido de B respondió sin dejar traza en el servidor durante la interrupción. Se conservaron los archivos locales previos de MLflow y se dejaron ambos contenedores en ejecución, con SQLite y artefactos en el volumen de Compose.

## Capturas

Se obtuvieron con Playwright y Chromium headless. La captura de la traza oculta los identificadores de cliente.

- [Respuesta de GET /health desde Docker](docker-api-health.png)
- [Traza real del pedido P005 en MLflow desde Docker](docker-mlflow-traza.png)
