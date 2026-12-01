"""API de interpretación de pedidos de NovaDistribuidora."""

import os
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter, time_ns

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .data import DatosPedidos, cargar_datos
from .interpreter import InterpretePedido, crear_interprete, modelo_configurado
from .observabilidad import configurar_mlflow, mlflow_disponible, registrar_traza
from .pedidos import ResultadoPedido, procesar_pedido
from .schemas import RespuestaPedido, SolicitudPedido

ARCHIVO_ENTORNO = Path(__file__).resolve().parents[1] / ".env"


def crear_app(
    *,
    datos: DatosPedidos | None = None,
    interpretar: InterpretePedido | None = None,
    comprobar_mlflow: Callable[[], bool] | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def iniciar(api: FastAPI):
        load_dotenv(ARCHIVO_ENTORNO)
        api.state.datos = datos
        if datos is None:
            try:
                api.state.datos = cargar_datos()
            except (OSError, ValueError, KeyError, AttributeError):
                api.state.datos = None

        api.state.interpretar = interpretar
        if interpretar is None and api.state.datos is not None:
            api.state.interpretar = crear_interprete(api.state.datos)
        api.state.modelo = modelo_configurado() if interpretar is None else "simulado"
        api.state.mlflow_uri = os.getenv("MLFLOW_TRACKING_URI", "").strip()
        if api.state.mlflow_uri:
            configurar_mlflow(api.state.mlflow_uri)
        yield

    api = FastAPI(lifespan=iniciar, docs_url=None, redoc_url=None, openapi_url=None)

    @api.exception_handler(RequestValidationError)
    async def solicitud_invalida(_request: Request, exc: RequestValidationError) -> JSONResponse:
        inicio_ns, inicio = time_ns(), perf_counter()
        detalle = [
            {campo: error[campo] for campo in ("loc", "msg", "type")}
            for error in exc.errors()
        ]
        if api.state.mlflow_uri:
            registrar_traza(None, api.state.modelo, ResultadoPedido(
                inicio_ns, perf_counter() - inicio, None, None, {}, 422, "Solicitud inválida.",
            ))
        return JSONResponse(status_code=422, content={"detail": detalle})

    @api.post("/v1/pedidos/interpretar", response_model=RespuestaPedido)
    def interpretar_pedido(solicitud: SolicitudPedido) -> RespuestaPedido:
        resultado = procesar_pedido(solicitud, api.state.datos, api.state.interpretar)
        if api.state.mlflow_uri:
            registrar_traza(solicitud, api.state.modelo, resultado)
        if resultado.respuesta is None:
            raise HTTPException(status_code=resultado.codigo, detail=resultado.error)
        return resultado.respuesta

    @api.get("/health")
    def health() -> dict[str, str]:
        if api.state.datos is None:
            return {"estado": "degradado", "motivo": "Datos de pedidos no disponibles"}
        if api.state.interpretar is None:
            return {"estado": "degradado", "motivo": "OpenRouter sin configurar"}
        disponible = (comprobar_mlflow() if comprobar_mlflow is not None
                      else not api.state.mlflow_uri or mlflow_disponible(api.state.mlflow_uri))
        if not disponible:
            return {"estado": "degradado", "motivo": "MLflow no disponible"}
        return {"estado": "ok"}

    return api


app = crear_app()
