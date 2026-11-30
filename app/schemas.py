"""Contrato del servicio y salida estructurada de la interpretación."""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    field_serializer,
    field_validator,
    model_validator,
)

EstadoPedido = Literal["confirmado", "requiere_revision", "fuera_de_alcance"]
MotivoPendiente = Literal[
    "producto_ambiguo", "producto_no_existe", "agotado_sin_sustituto", "cantidad_no_convertible"
]
MotivoRevision = MotivoPendiente | Literal["credito_excedido"]
UnidadVenta = Literal["fardo", "caja", "display", "quintal"]
UnidadSolicitada = UnidadVenta | Literal["suelta", "docena", "otra"]
Texto = Annotated[str, StringConstraints(min_length=1)]
CantidadVenta = Annotated[int, Field(strict=True, gt=0)]
Monto = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]


class SolicitudPedido(BaseModel):
    cliente_id: Texto
    fecha_hora: datetime
    mensajes: list[Texto] = Field(min_length=1)

    @field_validator("fecha_hora", mode="before")
    @classmethod
    def validar_fecha_hora(cls, valor: object) -> datetime:
        if not isinstance(valor, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}", valor
        ):
            raise ValueError("fecha_hora debe usar AAAA-MM-DDTHH:MM en hora de Guatemala")
        return datetime.strptime(valor, "%Y-%m-%dT%H:%M")

    @field_serializer("fecha_hora", when_used="json")
    def serializar_fecha_hora(self, valor: datetime) -> str:
        return valor.isoformat(timespec="minutes")

    @field_validator("mensajes")
    @classmethod
    def validar_mensajes(cls, mensajes: list[str]) -> list[str]:
        if any(not mensaje.strip() for mensaje in mensajes):
            raise ValueError("Los mensajes deben contener texto")
        return mensajes


class LineaPedido(BaseModel):
    sku: str
    cantidad: CantidadVenta
    precio_unitario: Monto
    descuento_pct: int
    subtotal: Monto


class Sustitucion(BaseModel):
    sku_solicitado: str
    sku_entregado: str
    cantidad: CantidadVenta


class Pendiente(BaseModel):
    motivo: MotivoPendiente
    texto: str
    opciones: list[str]


class RespuestaPedido(BaseModel):
    cliente_id: str
    estado: EstadoPedido
    lineas: list[LineaPedido]
    total: Monto
    fecha_entrega: date | None
    sustituciones: list[Sustitucion]
    pendientes: list[Pendiente]
    motivos_revision: list[MotivoRevision]
    mensaje_cliente: str


class MovimientoProducto(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operacion: Literal["agregar", "corregir", "eliminar"]
    sku: Texto
    texto: Texto
    cantidad: Decimal | None = None
    unidad: UnidadSolicitada | None = None


class ProductoPendiente(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operacion: Literal["pendiente"]
    motivo: Literal["producto_ambiguo", "producto_no_existe"]
    texto: Texto
    opciones: list[str] = Field(default_factory=list)


class PedidoHabitual(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operacion: Literal["habitual"]


class InterpretacionPedido(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fuera_de_alcance: bool
    operaciones: list[MovimientoProducto | ProductoPendiente | PedidoHabitual]

    @model_validator(mode="after")
    def validar_alcance(self) -> "InterpretacionPedido":
        if self.fuera_de_alcance and self.operaciones:
            raise ValueError("Un mensaje fuera de alcance no puede contener operaciones")
        return self
