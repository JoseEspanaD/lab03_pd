"""Carga de las tablas docentes y consultas en memoria."""

import os
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import pandas as pd

from .schemas import UnidadVenta

DIRECTORIO_DATOS = Path(__file__).resolve().parents[1] / "datos"
DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def _normalizar(texto: str) -> str:
    sin_tildes = "".join(
        letra for letra in unicodedata.normalize("NFD", texto.casefold())
        if not unicodedata.combining(letra)
    )
    return " ".join(sin_tildes.split())


@dataclass(frozen=True)
class Producto:
    sku: str
    nombre: str
    marca: str
    categoria: str
    presentacion: str
    unidad_venta: UnidadVenta
    unidades_por_empaque: int
    precio: Decimal
    disponible: bool
    sustituto_sku: str | None


@dataclass(frozen=True)
class Cliente:
    cliente_id: str
    dias_visita: frozenset[int]
    limite_credito: Decimal
    saldo_pendiente: Decimal


@dataclass(frozen=True)
class DatosPedidos:
    productos: dict[str, Producto]
    clientes: dict[str, Cliente]
    sinonimos: dict[str, tuple[str, ...]]
    escalas: dict[str, tuple[tuple[int, int], ...]]
    ultimos_entregados: dict[str, tuple[tuple[str, int], ...]]

    def buscar_alias(self, texto: str) -> tuple[str, ...]:
        return self.sinonimos.get(_normalizar(texto), ())

    def descuento(self, categoria: str, cantidad: int) -> int:
        return max(
            (porcentaje for minimo, porcentaje in self.escalas.get(categoria, ()) if cantidad >= minimo),
            default=0,
        )

    def ultimo_entregado(self, cliente_id: str) -> tuple[tuple[str, int], ...]:
        return self.ultimos_entregados.get(cliente_id, ())


def cargar_datos(directorio: str | Path | None = None) -> DatosPedidos:
    """Usa DATA_DIR o la carpeta datos del proyecto y carga cada ruta una vez por proceso."""
    ruta = directorio if directorio is not None else os.getenv("DATA_DIR", DIRECTORIO_DATOS)
    return _cargar_datos(Path(ruta).resolve())


@lru_cache(maxsize=None)
def _cargar_datos(directorio: Path) -> DatosPedidos:
    catalogo = pd.read_parquet(directorio / "productos.parquet")
    productos = {}
    for fila in catalogo.itertuples(index=False):
        productos[fila.sku] = Producto(
            sku=fila.sku,
            nombre=fila.nombre,
            marca=fila.marca,
            categoria=fila.categoria,
            presentacion=fila.presentacion,
            unidad_venta=fila.unidad_venta,
            unidades_por_empaque=fila.unidades_por_empaque,
            precio=Decimal(str(fila.precio)),
            disponible=fila.disponible,
            sustituto_sku=fila.sustituto_sku if pd.notna(fila.sustituto_sku) else None,
        )

    tabla_alias = pd.read_parquet(directorio / "sinonimos.parquet")
    sinonimos = defaultdict(dict)
    for fila in tabla_alias.itertuples(index=False):
        sinonimos[_normalizar(fila.alias)][fila.sku] = None

    tabla_clientes = pd.read_parquet(directorio / "clientes.parquet")
    clientes = {}
    dias_por_nombre = {_normalizar(dia): indice for indice, dia in enumerate(DIAS_SEMANA)}
    for fila in tabla_clientes.itertuples(index=False):
        clientes[fila.cliente_id] = Cliente(
            cliente_id=fila.cliente_id,
            dias_visita=frozenset(dias_por_nombre[_normalizar(dia)] for dia in fila.dias_visita.split(",")),
            limite_credito=Decimal(str(fila.limite_credito)),
            saldo_pendiente=Decimal(str(fila.saldo_pendiente)),
        )

    tabla_escalas = pd.read_parquet(directorio / "precios_escala.parquet")
    escalas = defaultdict(list)
    for fila in tabla_escalas.itertuples(index=False):
        escalas[fila.categoria].append((fila.cantidad_minima, fila.descuento_pct))

    historial = pd.read_parquet(directorio / "historial_pedidos.parquet")
    entregados = historial.loc[historial["estado"] == "entregado"]
    ultimos = entregados.sort_values(["fecha_entrega", "pedido_id"]).drop_duplicates(
        "cliente_id", keep="last"
    )
    lineas_ultimas = entregados.loc[entregados["pedido_id"].isin(ultimos["pedido_id"])]
    pedidos = defaultdict(list)
    for fila in lineas_ultimas.itertuples(index=False):
        pedidos[fila.cliente_id].append((fila.sku, fila.cantidad))

    return DatosPedidos(
        productos=productos,
        clientes=clientes,
        sinonimos={alias: tuple(skus) for alias, skus in sinonimos.items()},
        escalas={categoria: tuple(niveles) for categoria, niveles in escalas.items()},
        ultimos_entregados={cliente_id: tuple(lineas) for cliente_id, lineas in pedidos.items()},
    )
