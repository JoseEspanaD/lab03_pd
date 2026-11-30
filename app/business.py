"""Cálculo determinista de pedidos a partir de operaciones interpretadas."""

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from .data import Cliente, DatosPedidos, Producto
from .schemas import (
    EstadoPedido,
    InterpretacionPedido,
    LineaPedido,
    MotivoRevision,
    MovimientoProducto,
    PedidoHabitual,
    Pendiente,
    ProductoPendiente,
    RespuestaPedido,
    SolicitudPedido,
    Sustitucion,
)

CENTAVO = Decimal("0.01")


class ClienteInexistente(LookupError):
    """El identificador no figura en la tabla de clientes."""


def fecha_de_entrega(fecha_hora: datetime, cliente: Cliente) -> date:
    fecha_efectiva = fecha_hora.date()
    if fecha_hora.time() >= time(14):
        fecha_efectiva += timedelta(days=1)
    for dias in range(1, 8):
        visita = fecha_efectiva + timedelta(days=dias)
        if visita.weekday() in cliente.dias_visita:
            return visita
    raise ValueError(f"El cliente {cliente.cliente_id} no tiene días de visita")


def _cantidad_venta(movimiento: MovimientoProducto, producto: Producto) -> int | None:
    cantidad = movimiento.cantidad if movimiento.cantidad is not None else Decimal(1)
    numerador, denominador = cantidad.as_integer_ratio()
    match movimiento.unidad:
        case "docena":
            numerador *= 12
            denominador *= producto.unidades_por_empaque
        case "suelta":
            denominador *= producto.unidades_por_empaque
        case unidad if unidad is not None and unidad != producto.unidad_venta:
            return None
    unidades, residuo = divmod(numerador, denominador)
    return unidades if unidades > 0 and residuo == 0 else None


def _mensaje_cliente(estado: EstadoPedido, entrega: date | None) -> str:
    if estado == "requiere_revision":
        return "¡Gracias por su pedido! Un asesor lo revisará y le confirmará los detalles."
    if estado == "confirmado" and entrega is not None:
        return f"¡Gracias por su pedido! Está confirmado para el {entrega:%d/%m/%Y}."
    return "¡Gracias por escribirnos! Quedamos a la orden."


def resolver_pedido(
    solicitud: SolicitudPedido, interpretacion: InterpretacionPedido, datos: DatosPedidos
) -> RespuestaPedido:
    cliente = datos.clientes.get(solicitud.cliente_id)
    if cliente is None:
        raise ClienteInexistente(solicitud.cliente_id)

    solicitadas: dict[str, int] = {}
    textos: dict[str, str] = {}
    pendientes: list[Pendiente] = []
    cantidades_pendientes: dict[str, list[Pendiente]] = defaultdict(list)

    if any(isinstance(movimiento, PedidoHabitual) for movimiento in interpretacion.operaciones):
        for sku, cantidad in datos.ultimo_entregado(cliente.cliente_id):
            solicitadas[sku] = solicitadas.get(sku, 0) + cantidad

    for movimiento in interpretacion.operaciones:
        if isinstance(movimiento, PedidoHabitual):
            continue

        if isinstance(movimiento, ProductoPendiente):
            opciones = []
            if movimiento.motivo == "producto_ambiguo":
                opciones = list(dict.fromkeys(
                    sku for sku in movimiento.opciones if sku in datos.productos
                ))
            pendientes.append(Pendiente(
                motivo=movimiento.motivo, texto=movimiento.texto, opciones=opciones
            ))
            continue

        sku = movimiento.sku
        producto = datos.productos.get(sku)
        if producto is None:
            pendientes.append(Pendiente(motivo="producto_no_existe", texto=movimiento.texto, opciones=[]))
            continue

        if movimiento.operacion in ("corregir", "eliminar"):
            cantidades_pendientes.pop(sku, None)
        if movimiento.operacion == "eliminar":
            solicitadas.pop(sku, None)
            textos.pop(sku, None)
            continue

        cantidad = _cantidad_venta(movimiento, producto)
        if cantidad is None:
            if movimiento.operacion == "corregir":
                solicitadas.pop(sku, None)
            cantidades_pendientes[sku].append(Pendiente(
                motivo="cantidad_no_convertible", texto=movimiento.texto, opciones=[sku]
            ))
            continue

        textos[sku] = movimiento.texto
        if movimiento.operacion == "agregar":
            cantidad += solicitadas.get(sku, 0)
        solicitadas[sku] = cantidad

    for lista in cantidades_pendientes.values():
        pendientes.extend(lista)

    entregables: dict[str, int] = {}
    sustituciones: list[Sustitucion] = []
    for sku, cantidad in solicitadas.items():
        producto = datos.productos.get(sku)
        if producto is None:
            pendientes.append(Pendiente(motivo="producto_no_existe", texto=sku, opciones=[]))
            continue
        if not producto.disponible:
            sustituto = datos.productos.get(producto.sustituto_sku) if producto.sustituto_sku else None
            if sustituto is None or not sustituto.disponible:
                pendientes.append(Pendiente(
                    motivo="agotado_sin_sustituto",
                    texto=textos.get(sku, producto.nombre),
                    opciones=[sku],
                ))
                continue
            sustituciones.append(Sustitucion(
                sku_solicitado=sku, sku_entregado=sustituto.sku, cantidad=cantidad
            ))
            sku = sustituto.sku
        entregables[sku] = entregables.get(sku, 0) + cantidad

    lineas: list[LineaPedido] = []
    for sku, cantidad in entregables.items():
        producto = datos.productos[sku]
        descuento = datos.descuento(producto.categoria, cantidad)
        subtotal = cantidad * producto.precio * (1 - Decimal(descuento) / 100)
        lineas.append(LineaPedido(
            sku=sku,
            cantidad=cantidad,
            precio_unitario=producto.precio,
            descuento_pct=descuento,
            subtotal=subtotal.quantize(CENTAVO, rounding=ROUND_HALF_UP),
        ))

    total = sum((linea.subtotal for linea in lineas), Decimal("0.00"))
    motivos: list[MotivoRevision] = list(dict.fromkeys(pendiente.motivo for pendiente in pendientes))
    estado: EstadoPedido = "fuera_de_alcance"
    if not interpretacion.fuera_de_alcance and (lineas or pendientes):
        if cliente.saldo_pendiente + total > cliente.limite_credito:
            motivos.append("credito_excedido")
        estado = "requiere_revision" if motivos else "confirmado"

    entrega = fecha_de_entrega(solicitud.fecha_hora, cliente) if estado != "fuera_de_alcance" else None
    return RespuestaPedido(
        cliente_id=cliente.cliente_id,
        estado=estado,
        lineas=lineas,
        total=total,
        fecha_entrega=entrega,
        sustituciones=sustituciones,
        pendientes=pendientes,
        motivos_revision=motivos,
        mensaje_cliente=_mensaje_cliente(estado, entrega),
    )
