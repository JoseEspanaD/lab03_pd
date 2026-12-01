"""Evalúa el flujo de pedidos contra referencias calculadas con las políticas."""

import argparse
import json
import os
from datetime import date
from decimal import Decimal
from math import fsum
from pathlib import Path
from statistics import mean, quantiles
from time import sleep

import mlflow
from dotenv import load_dotenv

from app.data import cargar_datos
from app.interpreter import crear_interprete, modelo_configurado
from app.observabilidad import configurar_mlflow, redactar_credenciales, registrar_traza
from app.pedidos import procesar_pedido
from app.schemas import SolicitudPedido

CARPETA = Path(__file__).resolve().parent
RAIZ = CARPETA.parent
EXPERIMENTO = "NovaDistribuidora - Evaluacion"
CALIFICACIONES = (
    "estado", "lineas", "total", "fecha_entrega", "sustituciones", "pendientes", "motivos_revision",
)


def _monto(valor):
    return Decimal(str(valor))


def _fecha(valor):
    return None if valor is None else date.fromisoformat(valor)


def _lineas(filas):
    return sorted((
        f["sku"], f["cantidad"], _monto(f["precio_unitario"]), f["descuento_pct"], _monto(f["subtotal"]),
    ) for f in filas)


def _sustituciones(filas):
    return sorted((f["sku_solicitado"], f["sku_entregado"], f["cantidad"]) for f in filas)


def _pendientes(filas):
    return sorted((f["motivo"], tuple(sorted(f["opciones"]))) for f in filas)


def calificar(esperado, obtenido):
    if obtenido is None:
        return dict.fromkeys((*CALIFICACIONES, "texto_pendientes", "exactitud_global"), False)

    resultados = {
        "estado": esperado["estado"] == obtenido["estado"],
        "lineas": _lineas(esperado["lineas"]) == _lineas(obtenido["lineas"]),
        "total": _monto(esperado["total"]) == _monto(obtenido["total"]),
        "fecha_entrega": _fecha(esperado["fecha_entrega"]) == _fecha(obtenido["fecha_entrega"]),
        "sustituciones": _sustituciones(esperado["sustituciones"]) == _sustituciones(obtenido["sustituciones"]),
        "pendientes": _pendientes(esperado["pendientes"]) == _pendientes(obtenido["pendientes"]),
        "motivos_revision": sorted(esperado["motivos_revision"]) == sorted(obtenido["motivos_revision"]),
    }
    resultados["exactitud_global"] = all(resultados.values())
    resultados["texto_pendientes"] = sorted(p["texto"] for p in esperado["pendientes"]) == sorted(
        p["texto"] for p in obtenido["pendientes"]
    )
    return resultados


def evaluar_casos(casos, datos, interpretar, *, intervalo_s=0, modelo_traza=None):
    entradas = [(caso, SolicitudPedido.model_validate(caso["entrada"])) for caso in casos]
    resultados = []
    for caso, solicitud in entradas:
        resultado = procesar_pedido(solicitud, datos, interpretar)
        if modelo_traza is not None:
            registrar_traza(solicitud, modelo_traza, resultado)
        obtenido = resultado.respuesta.model_dump(mode="json") if resultado.respuesta else None
        resultados.append({
            "id": caso["id"], "tipo": caso["tipo"], "codigo": resultado.codigo, "error": resultado.error,
            "latencia_s": resultado.latencia_s, **resultado.consumo,
            "calificaciones": calificar(caso["esperado"], obtenido),
            "esperado": caso["esperado"], "obtenido": obtenido,
        })
        if resultado.codigo == 503:
            break
        # Mantiene la separación entre llamadas incluso al encadenar dos ejecuciones.
        if intervalo_s > resultado.latencia_s:
            sleep(intervalo_s - resultado.latencia_s)
    return resultados


def resumir(resultados):
    latencias = [r["latencia_s"] for r in resultados]
    metricas = {
        "casos": len(resultados), "errores": sum(r["error"] is not None for r in resultados),
        "latencia_media_s": mean(latencias), "latencia_p95_s": quantiles(latencias, n=100, method="inclusive")[94],
    }
    for nombre in resultados[0]["calificaciones"]:
        metricas[f"tasa_{nombre}"] = mean(r["calificaciones"][nombre] for r in resultados)
    # La tasa textual entre casos con pendientes evita que los pedidos sencillos la inflen.
    con_pendientes = [r for r in resultados if r["esperado"]["pendientes"] or (r["obtenido"] or {}).get("pendientes")]
    metricas["casos_con_pendientes"] = len(con_pendientes)
    metricas["tasa_texto_en_casos_con_pendientes"] = (
        mean(r["calificaciones"]["texto_pendientes"] for r in con_pendientes) if con_pendientes else None
    )
    for campo in ("tokens_entrada", "tokens_salida", "costo_usd"):
        valores = [r[campo] for r in resultados if r[campo] is not None]
        metricas[f"{campo}_conocidos"] = fsum(valores) if valores else None
        metricas[f"{campo}_desconocidos_casos"] = len(resultados) - len(valores)
    return metricas


def seleccionar_casos(ids=None, *, todos=False):
    rutas = (RAIZ / "ejemplos/mensajes_dev.jsonl", CARPETA / "mensajes_propios.jsonl")
    casos = {}
    for ruta in rutas:
        for linea in ruta.read_text(encoding="utf-8").splitlines():
            caso = json.loads(linea)
            if caso["id"] in casos:
                raise ValueError(f"ID duplicado en los archivos: {caso['id']}")
            casos[caso["id"]] = caso
    seleccion = list(casos) if todos else ids or json.loads((CARPETA / "muestra.json").read_text())
    if len(seleccion) != len(set(seleccion)):
        raise ValueError("Los IDs seleccionados deben ser únicos")
    faltantes = set(seleccion) - casos.keys()
    if faltantes:
        raise ValueError(f"IDs desconocidos: {', '.join(sorted(faltantes))}")
    return [casos[identificador] for identificador in seleccion]


def ejecutar_evaluacion(casos, datos, interpretar, modelo, uri, *, directorio=RAIZ / "evidencia", intervalo_s=0):
    configurar_mlflow(uri)
    mlflow.set_experiment(EXPERIMENTO)
    with mlflow.start_run(run_name=modelo) as run:
        ids = [caso["id"] for caso in casos]
        parametros = {"modelo": modelo, "casos": len(ids), "ids": ",".join(ids), "intervalo_s": intervalo_s}
        mlflow.log_params(parametros)
        resultados = evaluar_casos(casos, datos, interpretar, intervalo_s=intervalo_s, modelo_traza=modelo)
        metricas = resumir(resultados)
        directorio.mkdir(parents=True, exist_ok=True)
        informe = directorio / f"evaluacion-{run.info.run_id}.json"
        informe.write_text(json.dumps(redactar_credenciales({
            "run_id": run.info.run_id, "parametros": parametros, "metricas": metricas, "resultados": resultados,
        }), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        mlflow.log_metrics({k: v for k, v in metricas.items() if v is not None})
        if resultados[-1]["codigo"] == 503:
            mlflow.set_tag("evaluacion_interrumpida", "interprete_no_disponible")
        mlflow.log_artifact(str(informe))
    mlflow.flush_trace_async_logging()
    return informe


def main():
    load_dotenv(RAIZ / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modelo", default=modelo_configurado())
    seleccion = parser.add_mutually_exclusive_group()
    seleccion.add_argument("--ids", nargs="+", help="IDs en el orden de evaluación. Por defecto se usa muestra.json.")
    seleccion.add_argument("--todos", action="store_true", help="Evalúa los 84 casos docentes y los cinco propios.")
    args = parser.parse_args()
    try:
        casos = seleccionar_casos(args.ids, todos=args.todos)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    uri = os.getenv("MLFLOW_TRACKING_URI", "").strip()
    if not uri:
        parser.error("Configura MLFLOW_TRACKING_URI antes de ejecutar la evaluación")
    if not args.modelo.endswith(":free"):
        parser.error("Selecciona un modelo de OpenRouter con sufijo :free")
    datos = cargar_datos()
    interpretar = crear_interprete(datos, modelo_id=args.modelo)
    if interpretar is None:
        parser.error("Configura OPENROUTER_API_KEY antes de ejecutar la evaluación")
    informe = ejecutar_evaluacion(casos, datos, interpretar, args.modelo, uri, intervalo_s=3.1)
    print(informe)
    if json.loads(informe.read_text(encoding="utf-8"))["resultados"][-1]["codigo"] == 503:
        parser.exit(1, "Evaluación detenida: el intérprete no está disponible.\n")


if __name__ == "__main__":
    main()
