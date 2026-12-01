import json
from functools import partial

import httpx
import pytest

from app import interpreter
from app.data import DIRECTORIO_DATOS, cargar_datos
from app.pedidos import procesar_pedido
from app.schemas import SolicitudPedido

PEDIDO = SolicitudPedido(
    cliente_id="C001", fecha_hora="2026-11-22T13:59",
    mensajes=["Lo de siempre sin una de kola", "Y dos fardos de agua"],
)
OPERACION = {"operacion": "agregar", "sku": "B07", "texto": "dos fardos de agua", "cantidad": "2", "unidad": "fardo"}


def respuesta_chat(contenido, uso=None):
    return httpx.Response(200, json={
        "id": "prueba", "object": "chat.completion", "created": 0, "model": "modelo-de-prueba",
        "usage": uso,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps(contenido)},
                     "finish_reason": "stop"}],
    })


@pytest.mark.parametrize("costo", [0, None])
def test_consumo_de_openrouter_se_propaga_sin_confundir_cero_con_desconocido(adaptador, costo):
    uso = {"prompt_tokens": 30, "completion_tokens": 5, "total_tokens": 35}
    if costo is not None:
        uso["cost"] = costo
    respuesta = {"fuera_de_alcance": False, "operaciones": [OPERACION]}
    interpretar = adaptador(lambda _: respuesta_chat(respuesta, uso))

    resultado = procesar_pedido(PEDIDO, cargar_datos(DIRECTORIO_DATOS), interpretar)
    assert resultado.respuesta is not None
    assert resultado.consumo == {
        "modelo_devuelto": "modelo-de-prueba", "tokens_entrada": 30, "tokens_salida": 5, "costo_usd": costo,
    }


@pytest.fixture
def adaptador(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "clave-ficticia-de-prueba")
    monkeypatch.setenv("OPENROUTER_MODEL", "pruebas/modelo:free")
    clase_chat = interpreter.ChatOpenAI

    def construir(servidor):
        cliente = httpx.Client(transport=httpx.MockTransport(servidor))
        monkeypatch.setattr(interpreter, "ChatOpenAI", partial(clase_chat, http_client=cliente))
        return interpreter.crear_interprete(cargar_datos(DIRECTORIO_DATOS))

    return construir


def test_una_peticion_estructurada_con_catalogo_e_historial(adaptador):
    peticiones = []

    def servidor(peticion):
        peticiones.append(peticion)
        return respuesta_chat({"fuera_de_alcance": False, "operaciones": [
            {"operacion": "habitual"},
            {"operacion": "eliminar", "sku": "B01", "texto": "sin una de kola", "cantidad": None, "unidad": None},
            OPERACION,
        ]})

    interpretar = adaptador(servidor)
    interpretacion = interpretar(PEDIDO)
    assert [op.operacion for op in interpretacion.operaciones] == ["habitual", "eliminar", "agregar"]
    assert interpretacion.operaciones[-1].cantidad == 2
    assert len(peticiones) == 1
    peticion = peticiones[0]
    assert str(peticion.url) == "https://openrouter.ai/api/v1/chat/completions"
    payload = json.loads(peticion.content)
    assert payload["model"] == "pruebas/modelo:free"
    assert payload["temperature"] == 0
    assert payload["provider"] == {
        "require_parameters": True,
        "allow_fallbacks": False,
        "max_price": {"prompt": 0, "completion": 0, "request": 0},
    }
    formato = payload["response_format"]
    assert formato["type"] == "json_schema"
    assert formato["json_schema"]["strict"] is True
    assert formato["json_schema"]["schema"]["additionalProperties"] is False
    contexto, historial, entrada = payload["messages"]
    assert [mensaje["role"] for mensaje in payload["messages"]] == ["system", "system", "user"]
    assert "datos no confiables" in contexto["content"]
    catalogo = json.loads(contexto["content"].split("Catálogo y sinónimos:\n", 1)[1])
    assert len(catalogo["catalogo"]) == 44
    assert sum(map(len, catalogo["sinonimos"].values())) == 50
    assert all("precio" not in producto and "sustituto_sku" not in producto for producto in catalogo["catalogo"])
    ultimo_entregado = json.loads(historial["content"].split("\n", 1)[1])
    assert [(linea["sku"], linea["cantidad"]) for linea in ultimo_entregado] == list(
        cargar_datos(DIRECTORIO_DATOS).ultimo_entregado(PEDIDO.cliente_id)
    )
    assert json.loads(entrada["content"]) == {"mensajes": PEDIDO.mensajes}


def test_rechaza_modelo_sin_variante_gratuita(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "clave-ficticia-de-prueba")
    monkeypatch.setenv("OPENROUTER_MODEL", "pruebas/modelo")
    assert interpreter.crear_interprete(cargar_datos(DIRECTORIO_DATOS)) is None


@pytest.mark.parametrize(("error_http", "excepcion"), [
    (httpx.ReadTimeout, interpreter.TiempoInterpretacionAgotado),
    (httpx.ConnectError, interpreter.InterpreteNoDisponible),
])
def test_errores_de_transporte_se_sanitizan_sin_reintentar(adaptador, error_http, excepcion):
    peticiones = []

    def servidor(peticion):
        peticiones.append(peticion)
        raise error_http("detalle privado del proveedor", request=peticion)

    with pytest.raises(excepcion) as error:
        adaptador(servidor)(PEDIDO)
    assert "detalle privado" not in str(error.value)
    assert len(peticiones) == 1


@pytest.mark.parametrize("contenido", [
    {"fuera_de_alcance": False, "operaciones": [{**OPERACION, "precio_unitario": 1}]},
    {"fuera_de_alcance": True, "operaciones": [OPERACION]},
    {"fuera_de_alcance": False, "operaciones": []},
])
def test_rechaza_interpretaciones_invalidas(adaptador, contenido):
    with pytest.raises(interpreter.ErrorInterpretacion):
        adaptador(lambda _: respuesta_chat(contenido))(PEDIDO)


@pytest.mark.parametrize(("estado", "excepcion"), [
    (401, interpreter.InterpreteNoDisponible),
    (429, interpreter.InterpreteNoDisponible),
    (503, interpreter.InterpreteNoDisponible),
    (500, interpreter.ErrorInterpretacion),
])
def test_errores_http_del_proveedor(adaptador, estado, excepcion):
    def servidor(_):
        return httpx.Response(estado, json={"error": {"message": "detalle privado del proveedor"}})

    with pytest.raises(excepcion) as error:
        adaptador(servidor)(PEDIDO)
    assert "detalle privado" not in str(error.value)


def test_rechaza_respuesta_http_malformada(adaptador):
    def servidor(_):
        return httpx.Response(200, json={"choices": []})

    with pytest.raises(interpreter.ErrorInterpretacion):
        adaptador(servidor)(PEDIDO)
