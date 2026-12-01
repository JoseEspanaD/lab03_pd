"""Trazas de pedidos con la cola asíncrona de MLflow."""

import logging
import os
import re

import httpx
import mlflow

from .pedidos import ResultadoPedido
from .schemas import SolicitudPedido

LOG = logging.getLogger(__name__)
CLAVE_OPENROUTER = re.compile(r"sk-or-v1-[a-zA-Z0-9_-]+")


def configurar_mlflow(uri: str) -> None:
    os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "2")
    os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
    os.environ["MLFLOW_ENABLE_ASYNC_TRACE_LOGGING"] = "true"
    mlflow.set_tracking_uri(uri)


def mlflow_disponible(uri: str) -> bool:
    try:
        with httpx.stream("GET", uri.rstrip("/") + "/health", timeout=0.5) as respuesta:
            return respuesta.status_code == 200
    except (httpx.HTTPError, httpx.InvalidURL):
        return False


def redactar_credenciales(objeto):
    secretos = [os.getenv(variable, "").strip() for variable in (
        "OPENROUTER_API_KEY", "MLFLOW_TRACKING_TOKEN", "MLFLOW_TRACKING_PASSWORD",
    )]

    def limpiar(valor):
        if isinstance(valor, str):
            valor = CLAVE_OPENROUTER.sub("[redactado]", valor)
            for secreto in secretos:
                if secreto:
                    valor = valor.replace(secreto, "[redactado]")
        elif isinstance(valor, list):
            return [limpiar(elemento) for elemento in valor]
        elif isinstance(valor, dict):
            return {clave: limpiar(elemento) for clave, elemento in valor.items()}
        return valor

    return limpiar(objeto)


def registrar_traza(solicitud: SolicitudPedido | None, modelo: str, resultado: ResultadoPedido) -> None:
    try:
        salida = redactar_credenciales({
            "interpretacion": resultado.interpretacion.model_dump(mode="json") if resultado.interpretacion else None,
            "respuesta": resultado.respuesta.model_dump(mode="json") if resultado.respuesta else None,
            "error": resultado.error,
        })
        span = mlflow.start_span_no_context(
            "interpretar_pedido", span_type="CHAIN", experiment_id="0", start_time_ns=resultado.inicio_ns,
            inputs=redactar_credenciales(solicitud.model_dump(mode="json")) if solicitud else None,
            attributes=redactar_credenciales({
                "modelo": modelo, "latencia_s": resultado.latencia_s, "codigo_http": resultado.codigo,
                **resultado.consumo,
            }),
        )
        span.end(
            outputs=salida, status="ERROR" if resultado.error else "OK",
            end_time_ns=resultado.inicio_ns + round(resultado.latencia_s * 1_000_000_000),
        )
    except Exception:
        LOG.warning("No fue posible registrar la traza de MLflow")
