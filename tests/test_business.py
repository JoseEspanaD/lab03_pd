from dataclasses import replace
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest
from pydantic import ValidationError

from app.business import ClienteInexistente, resolver_pedido
from app.data import DIRECTORIO_DATOS, cargar_datos
from app.schemas import InterpretacionPedido, SolicitudPedido


@pytest.fixture(scope="module")
def datos():
    return cargar_datos(DIRECTORIO_DATOS)


def movimiento(sku, cantidad=None, unidad=None, operacion="agregar"):
    return dict(operacion=operacion, sku=sku, texto=f"Producto {sku}", cantidad=cantidad, unidad=unidad)


def resolver(datos, *operaciones, cliente_id="C001", fecha_hora="2026-11-22T09:00", fuera=False):
    solicitud = SolicitudPedido(cliente_id=cliente_id, fecha_hora=fecha_hora, mensajes=["Mi pedido"])
    interpretacion = InterpretacionPedido(fuera_de_alcance=fuera, operaciones=list(operaciones))
    return resolver_pedido(solicitud, interpretacion, datos)


def test_carga_configurable_en_memoria(monkeypatch, datos):
    monkeypatch.setenv("DATA_DIR", str(DIRECTORIO_DATOS))
    assert cargar_datos() is datos
    assert datos.buscar_alias("  ENERGÍA   MAX ") == ("B11",)


@pytest.mark.parametrize(("sku", "cantidad", "unidad", "esperada"), [
    ("B11", 48, "suelta", 4),
    ("L03", 1, "docena", 1),
    ("B01", 2, "docena", 1),
    ("S06", None, None, 1),
    ("B02", 3, None, 3),
    ("A02", 2, "quintal", 2),
])
def test_conversiones_y_valores_por_defecto(datos, sku, cantidad, unidad, esperada):
    pedido = resolver(datos, movimiento(sku, cantidad, unidad))
    assert pedido.estado == "confirmado"
    assert pedido.lineas[0].cantidad == esperada
    assert not pedido.pendientes


@pytest.mark.parametrize(("cantidad", "unidad"), [
    (36, "suelta"), (1, "docena"), ("1.5", "fardo"), (0, None), (-2, None), (2, "caja"),
])
def test_cantidad_no_convertible(datos, cantidad, unidad):
    pedido = resolver(datos, movimiento("B01", cantidad, unidad))
    assert pedido.estado == "requiere_revision"
    assert pedido.lineas == []
    assert pedido.total == Decimal("0.00")
    assert pedido.motivos_revision == ["cantidad_no_convertible"]
    assert pedido.pendientes[0].opciones == ["B01"]


def test_repeticiones_y_descuentos_por_linea(datos):
    pedido = resolver(datos, movimiento("B01", 10), movimiento("B01", 10), movimiento("B02", 5))
    kola_600, kola_1500 = pedido.lineas
    assert (kola_600.cantidad, kola_600.descuento_pct, kola_600.subtotal) == (20, 5, Decimal("2280.00"))
    assert (kola_1500.descuento_pct, kola_1500.subtotal) == (0, Decimal("720.00"))
    assert pedido.total == Decimal("3000.00")


def test_redondeo_mitad_hacia_arriba_por_linea(datos):
    productos = dict(datos.productos)
    for sku in ("B01", "B02"):
        productos[sku] = replace(productos[sku], precio=Decimal("1.005"))
    pedido = resolver(replace(datos, productos=productos), movimiento("B01"), movimiento("B02"))
    assert [linea.subtotal for linea in pedido.lineas] == [Decimal("1.01"), Decimal("1.01")]
    assert pedido.total == Decimal("2.02")
    assert pedido.model_dump(mode="json")["total"] == 2.02


def test_sustitucion_conserva_unidades_de_venta_y_consolida_sku(datos):
    pedido = resolver(datos, movimiento("B03", 24, "suelta"), movimiento("B02", 6))
    assert pedido.estado == "confirmado"
    assert [item.model_dump() for item in pedido.sustituciones] == [
        {"sku_solicitado": "B03", "sku_entregado": "B02", "cantidad": 4}
    ]
    assert len(pedido.lineas) == 1
    linea = pedido.lineas[0]
    assert (linea.sku, linea.cantidad, linea.precio_unitario, linea.descuento_pct) == (
        "B02", 10, Decimal("144.0"), 3
    )


def test_agotado_sin_sustituto_conserva_fragmento_y_no_genera_linea(datos):
    pedido = resolver(datos, movimiento("A13"), movimiento("B01", 2))
    assert [linea.sku for linea in pedido.lineas] == ["B01"]
    assert pedido.sustituciones == []
    assert pedido.pendientes[0].model_dump() == {
        "motivo": "agotado_sin_sustituto", "texto": "Producto A13", "opciones": ["A13"]
    }
    assert pedido.motivos_revision == ["agotado_sin_sustituto"]
    assert "asesor" in pedido.mensaje_cliente
    assert "A13" not in pedido.mensaje_cliente


@pytest.mark.parametrize(("credito", "estado", "motivos"), [
    (500, "requiere_revision", ["credito_excedido"]),
    (600, "confirmado", []),
])
def test_credito_incluye_saldo_y_acepta_igualdad(datos, credito, estado, motivos):
    clientes = dict(datos.clientes)
    cliente = clientes["C001"]
    clientes[cliente.cliente_id] = replace(cliente, limite_credito=cliente.saldo_pendiente + credito)
    pedido = resolver(replace(datos, clientes=clientes), movimiento("B01", 5))
    assert pedido.estado == estado
    assert pedido.total == Decimal("600.00")
    assert pedido.motivos_revision == motivos
    assert pedido.pendientes == []


@pytest.mark.parametrize(("fecha_hora", "entrega"), [
    ("2026-11-22T13:59", date(2026, 11, 23)),
    ("2026-11-22T14:00", date(2026, 11, 26)),
    ("2026-11-22T20:30", date(2026, 11, 26)),
    ("2026-11-23T09:00", date(2026, 11, 26)),
])
def test_entrega_estrictamente_posterior_con_corte(datos, fecha_hora, entrega):
    pedido = resolver(datos, movimiento("B01"), fecha_hora=fecha_hora)
    assert pedido.fecha_entrega == entrega


def test_habitual_usa_ultimo_entregado_y_aplica_cambios(datos):
    historial = pd.read_parquet(DIRECTORIO_DATOS / "historial_pedidos.parquet")
    pedidos = historial.loc[historial.cliente_id == "C002"]
    assert pedidos.sort_values("fecha_entrega").iloc[-1].estado == "cancelado"
    entregados = pedidos.loc[pedidos.estado == "entregado"]
    ultimo = entregados.loc[entregados.fecha_entrega == entregados.fecha_entrega.max()]
    esperado = dict(zip(ultimo.sku, ultimo.cantidad, strict=True))
    assert dict(datos.ultimo_entregado("C002")) == esperado

    sku_quitado = next(iter(esperado))
    pedido = resolver(
        datos, movimiento(sku_quitado, operacion="eliminar"), {"operacion": "habitual"},
        movimiento("B01", 2), cliente_id="C002",
    )
    esperado.pop(sku_quitado)
    esperado["B01"] = esperado.get("B01", 0) + 2
    assert {linea.sku: linea.cantidad for linea in pedido.lineas} == esperado


def test_correccion_y_eliminacion_antes_de_sustituir(datos):
    pedido = resolver(
        datos, movimiento("B01", 3), movimiento("B01", 5, operacion="corregir"),
        movimiento("A07"), movimiento("A07", operacion="eliminar"),
    )
    assert [(linea.sku, linea.cantidad) for linea in pedido.lineas] == [("B01", 5)]
    assert pedido.sustituciones == []


def test_correccion_valida_reemplaza_una_cantidad_no_convertible(datos):
    pedido = resolver(
        datos, movimiento("B01", 36, "suelta"), movimiento("B01", 48, "suelta", operacion="corregir")
    )
    assert pedido.estado == "confirmado"
    assert pedido.lineas[0].cantidad == 2
    assert pedido.pendientes == []


def test_ambiguedad_sku_desconocido_y_credito(datos):
    pedido = resolver(
        datos,
        dict(operacion="pendiente", motivo="producto_ambiguo", texto="una caja de aceite",
             opciones=["A06", "A07", "INVENTADO", "A06"]),
        movimiento("INVENTADO"), movimiento("B01", 5), cliente_id="C015",
    )
    assert pedido.estado == "requiere_revision"
    assert [linea.sku for linea in pedido.lineas] == ["B01"]
    assert pedido.pendientes[0].texto == "una caja de aceite"
    assert pedido.pendientes[0].opciones == ["A06", "A07"]
    assert pedido.pendientes[1].opciones == []
    assert pedido.motivos_revision == ["producto_ambiguo", "producto_no_existe", "credito_excedido"]


def test_fuera_de_alcance(datos):
    pedido = resolver(datos, fuera=True)
    assert pedido.estado == "fuera_de_alcance"
    assert pedido.fecha_entrega is None
    assert pedido.total == Decimal("0.00")
    assert pedido.lineas == pedido.pendientes == pedido.sustituciones == pedido.motivos_revision == []


def test_pedido_vacio_tras_quitar_la_ultima_linea(datos):
    pedido = resolver(datos, movimiento("B01"), movimiento("B01", operacion="eliminar"))
    assert pedido.estado == "fuera_de_alcance"
    assert pedido.fecha_entrega is None


def test_cliente_desconocido(datos):
    with pytest.raises(ClienteInexistente):
        resolver(datos, movimiento("B01"), cliente_id="C999")


@pytest.mark.parametrize(("fecha", "mensajes"), [
    ("2026-11-22T13:59:00", ["Hola"]), ("2026-11-22T13:59Z", ["Hola"]),
    ("2026-11-22T24:00", ["Hola"]), ("2026-02-30T13:59", ["Hola"]),
    ("2026-11-22T13:59", []), ("2026-11-22T13:59", ["  "]),
])
def test_validacion_de_solicitud(fecha, mensajes):
    with pytest.raises(ValidationError):
        SolicitudPedido(cliente_id="C001", fecha_hora=fecha, mensajes=mensajes)


def test_solicitud_serializa_fecha_hora_con_precision_de_minutos():
    entrada = {"cliente_id": "C001", "fecha_hora": "2026-11-22T13:59", "mensajes": ["Hola"]}
    assert SolicitudPedido.model_validate(entrada).model_dump(mode="json") == entrada


def test_interpretacion_rechaza_campos_comerciales():
    with pytest.raises(ValidationError):
        InterpretacionPedido(fuera_de_alcance=False, operaciones=[
            {**movimiento("B01", 2), "precio_unitario": 1, "descuento_pct": 99}
        ])
