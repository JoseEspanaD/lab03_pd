"""Flujo compartido por la API y el evaluador."""

from dataclasses import dataclass
from time import perf_counter, time_ns

from .business import resolver_pedido
from .data import DatosPedidos
from .interpreter import (
    ErrorInterpretacion,
    InterpreteNoDisponible,
    InterpretePedido,
    TiempoInterpretacionAgotado,
    consumo_actual,
)
from .schemas import InterpretacionPedido, RespuestaPedido, SolicitudPedido


@dataclass(frozen=True)
class ResultadoPedido:
    inicio_ns: int
    latencia_s: float
    interpretacion: InterpretacionPedido | None
    respuesta: RespuestaPedido | None
    consumo: dict
    codigo: int = 200
    error: str | None = None


def procesar_pedido(
    solicitud: SolicitudPedido, datos: DatosPedidos | None, interpretar: InterpretePedido | None,
) -> ResultadoPedido:
    inicio_ns = time_ns()
    inicio = perf_counter()
    interpretacion = respuesta = None
    consumo = dict.fromkeys(("modelo_devuelto", "tokens_entrada", "tokens_salida", "costo_usd"))
    codigo, error = 200, None
    token = consumo_actual.set(consumo)
    try:
        if datos is None:
            codigo, error = 503, "Los datos de pedidos no están disponibles."
        elif solicitud.cliente_id not in datos.clientes:
            codigo, error = 404, "El cliente no existe."
        elif interpretar is None:
            codigo, error = 503, "El intérprete no está configurado."
        else:
            interpretacion = interpretar(solicitud)
            respuesta = resolver_pedido(solicitud, interpretacion, datos)
    except TiempoInterpretacionAgotado:
        codigo, error = 504, "El intérprete excedió el tiempo de espera."
    except InterpreteNoDisponible:
        codigo, error = 503, "El intérprete no está disponible."
    except ErrorInterpretacion:
        codigo, error = 502, "No se obtuvo una interpretación válida."
    finally:
        consumo_actual.reset(token)

    return ResultadoPedido(inicio_ns, perf_counter() - inicio, interpretacion, respuesta, consumo, codigo, error)
