"""API de interpretación de pedidos de NovaDistribuidora."""

from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .business import resolver_pedido
from .data import DatosPedidos, cargar_datos
from .interpreter import (
    ErrorInterpretacion,
    InterpreteNoDisponible,
    InterpretePedido,
    TiempoInterpretacionAgotado,
    crear_interprete,
)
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
        yield

    api = FastAPI(lifespan=iniciar, docs_url=None, redoc_url=None, openapi_url=None)

    @api.exception_handler(RequestValidationError)
    async def solicitud_invalida(_request: Request, exc: RequestValidationError) -> JSONResponse:
        detalle = [
            {campo: error[campo] for campo in ("loc", "msg", "type")}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": detalle})

    @api.post("/v1/pedidos/interpretar", response_model=RespuestaPedido)
    def interpretar_pedido(solicitud: SolicitudPedido) -> RespuestaPedido:
        datos_activos = api.state.datos
        if datos_activos is None:
            raise HTTPException(status_code=503, detail="Los datos de pedidos no están disponibles.")
        if solicitud.cliente_id not in datos_activos.clientes:
            raise HTTPException(status_code=404, detail="El cliente no existe.")
        interprete = api.state.interpretar
        if interprete is None:
            raise HTTPException(status_code=503, detail="El intérprete no está configurado.")

        try:
            resultado = interprete(solicitud)
        except TiempoInterpretacionAgotado:
            raise HTTPException(status_code=504, detail="El intérprete excedió el tiempo de espera.") from None
        except InterpreteNoDisponible:
            raise HTTPException(status_code=503, detail="El intérprete no está disponible.") from None
        except ErrorInterpretacion:
            raise HTTPException(status_code=502, detail="No se obtuvo una interpretación válida.") from None
        return resolver_pedido(solicitud, resultado, datos_activos)

    @api.get("/health")
    def health() -> dict[str, str]:
        if api.state.datos is None:
            return {"estado": "degradado", "motivo": "Datos de pedidos no disponibles"}
        if api.state.interpretar is None:
            return {"estado": "degradado", "motivo": "OpenRouter sin configurar"}
        if comprobar_mlflow is not None and not comprobar_mlflow():
            return {"estado": "degradado", "motivo": "MLflow no disponible"}
        return {"estado": "ok"}

    return api


app = crear_app()
