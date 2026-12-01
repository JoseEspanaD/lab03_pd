from copy import deepcopy
from unittest.mock import Mock

import pytest

from app.data import DIRECTORIO_DATOS, cargar_datos
from app.interpreter import InterpreteNoDisponible, consumo_actual
from app.schemas import InterpretacionPedido
from evaluacion.evaluar import calificar, evaluar_casos, resumir, seleccionar_casos


def test_muestra_completa_y_seleccion_por_id():
    muestra = seleccionar_casos()
    assert len(muestra) == 15
    assert sum(c["id"].startswith("P") for c in muestra) == 5
    assert len(seleccionar_casos(todos=True)) == 89
    assert [c["id"] for c in seleccionar_casos(["P001", "D082"])] == ["P001", "D082"]
    with pytest.raises(ValueError, match="IDs desconocidos"):
        seleccionar_casos(["inexistente"])


def test_ignora_orden_y_formato_numerico():
    casos = seleccionar_casos(["D032", "D082"])
    for caso in casos:
        esperado = caso["esperado"]
        obtenido = deepcopy(esperado)
        for campo in ("lineas", "pendientes", "sustituciones", "motivos_revision"):
            obtenido[campo].reverse()
        for pendiente in obtenido["pendientes"]:
            pendiente["opciones"].reverse()
        obtenido["total"] = f"{esperado['total']:.3f}"
        assert all(calificar(esperado, obtenido).values())


@pytest.mark.parametrize(("cambio", "metrica"), [
    ({"sku": "A13"}, "lineas"), ({"cantidad": 2}, "lineas"), ({"precio_unitario": 419}, "lineas"),
    ({"descuento_pct": 5}, "lineas"), ({"subtotal": 419}, "lineas"),
    ({"opciones": []}, "pendientes"), ({"motivo": "producto_no_existe"}, "pendientes"),
])
def test_detecta_diferencias_semanticas_aunque_el_texto_coincida(cambio, metrica):
    esperado = seleccionar_casos(["D082"])[0]["esperado"]
    obtenido = deepcopy(esperado)
    obtenido[metrica][0].update(cambio)
    calificaciones = calificar(esperado, obtenido)
    assert not calificaciones[metrica]
    assert not calificaciones["exactitud_global"]
    assert calificaciones["texto_pendientes"]


def test_texto_distinto_no_reduce_exactitud_semantica():
    esperado = seleccionar_casos(["D082"])[0]["esperado"]
    obtenido = deepcopy(esperado)
    obtenido["pendientes"][0]["texto"] = "dos cajas de aceite"
    calificaciones = calificar(esperado, obtenido)
    assert calificaciones["pendientes"] and calificaciones["exactitud_global"]
    assert not calificaciones["texto_pendientes"]


def test_evaluacion_incluye_fallos_y_distingue_costo_desconocido_de_cero():
    casos = seleccionar_casos(["D002", "D082", "P001"])

    def simulacion(_):
        consumo_actual.get().update(tokens_entrada=20, tokens_salida=5, costo_usd=0)
        return InterpretacionPedido(fuera_de_alcance=True, operaciones=[])

    def fallo(_):
        raise InterpreteNoDisponible("detalle que debe quedar privado")

    interpretar = Mock()
    interpretar.side_effect = lambda s: simulacion(s) if interpretar.call_count == 1 else fallo(s)
    resultados = evaluar_casos(casos, cargar_datos(DIRECTORIO_DATOS), interpretar)
    assert interpretar.call_count == 2
    assert all(resultados[0]["calificaciones"].values())
    assert not any(resultados[1]["calificaciones"].values())
    assert resultados[1]["codigo"] == 503 and resultados[1]["obtenido"] is None
    assert "privado" not in resultados[1]["error"]
    resultados[0]["latencia_s"], resultados[1]["latencia_s"] = 1, 3
    metricas = resumir(resultados)
    assert metricas["tasa_exactitud_global"] == 0.5
    assert metricas["tasa_texto_en_casos_con_pendientes"] == 0
    assert metricas["errores"] == 1
    assert metricas["latencia_media_s"] == 2 and metricas["latencia_p95_s"] == pytest.approx(2.9)
    assert metricas["costo_usd_conocidos"] == 0 and metricas["costo_usd_desconocidos_casos"] == 1
    assert metricas["tokens_entrada_conocidos"] == 20 and metricas["tokens_salida_conocidos"] == 5
    assert resumir(resultados[1:])["costo_usd_conocidos"] is None
