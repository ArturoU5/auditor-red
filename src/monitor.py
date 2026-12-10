"""Monitoreo del estado de la red Cisco: consulta RESTCONF, reportes y Webex.

Codigos de salida: 0 correcto, 1 algun dispositivo inalcanzable o con
interfaces caidas, 2 error de configuracion.
"""
import argparse
import csv
import logging
import os
import sys
from datetime import datetime

import yaml

from cisco_restconf import ClienteRestconf, ErrorRestconf
from webex import ErrorWebex, enviar_mensaje

LOG = logging.getLogger("red.monitor")
# Segun la version de IOS-XE, el estado llega como "up" o como valores de Cisco.
OPER_UP = {"up", "if-oper-state-ready"}
ADMIN_UP = {"up", "if-state-up"}


def cargar_dispositivos(ruta):
    with open(ruta, encoding="utf-8") as f:
        datos = yaml.safe_load(f) or {}
    lista = datos.get("dispositivos", [])
    if not lista:
        raise ValueError("No hay dispositivos en {}".format(ruta))
    return lista


def interpretar_verificacion(valor):
    """RESTCONF_VERIFY: 'true' (defecto), 'false' (solo laboratorio) o ruta a un CA."""
    v = (valor or "true").strip()
    if v.lower() == "true":
        return True
    if v.lower() == "false":
        LOG.warning("Verificacion SSL desactivada: usar solo en laboratorio")
        return False
    return v


def consultar_dispositivo(disp, usuario, password, verificar):
    cliente = ClienteRestconf(disp["host"], usuario, password,
                              puerto=disp.get("puerto", 443), verificar_ssl=verificar)
    base = {"nombre": disp["nombre"], "host": disp["host"]}
    try:
        base.update(alcanzable=True, interfaces=cliente.estado_interfaces(), error="")
    except ErrorRestconf as exc:
        LOG.error("%s", exc)
        base.update(alcanzable=False, interfaces=[], error=str(exc))
    return base


def analizar(resultados):
    caidas, total, arriba = [], 0, 0
    for r in resultados:
        for i in r["interfaces"]:
            total += 1
            if i["estado_oper"] in OPER_UP:
                arriba += 1
            elif i["estado_admin"] in ADMIN_UP:
                caidas.append({"dispositivo": r["nombre"], "interfaz": i["nombre"]})
    return {
        "dispositivos": len(resultados),
        "alcanzables": sum(1 for r in resultados if r["alcanzable"]),
        "inalcanzables": [r["nombre"] for r in resultados if not r["alcanzable"]],
        "interfaces": total, "interfaces_up": arriba, "caidas": caidas,
    }


def exportar_csv(resultados, ruta):
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["dispositivo", "host", "interfaz", "estado_admin", "estado_oper"])
        for r in resultados:
            for i in r["interfaces"]:
                w.writerow([r["nombre"], r["host"], i["nombre"],
                            i["estado_admin"], i["estado_oper"]])


def resumen_markdown(analisis, fecha):
    lineas = [
        "**Reporte de estado de red** ({})".format(fecha),
        "- Dispositivos alcanzables: {}/{}".format(
            analisis["alcanzables"], analisis["dispositivos"]),
        "- Interfaces activas: {}/{}".format(analisis["interfaces_up"], analisis["interfaces"]),
    ]
    if analisis["inalcanzables"]:
        lineas.append("- Inalcanzables: " + ", ".join(analisis["inalcanzables"]))
    if analisis["caidas"]:
        lineas.append("- Interfaces caidas (admin up, oper down):")
        lineas += ["  - {dispositivo}: {interfaz}".format(**c) for c in analisis["caidas"]]
    else:
        lineas.append("- Sin interfaces caidas")
    return "\n".join(lineas)


def configurar_logging(carpeta="logs"):
    os.makedirs(carpeta, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler(),
                  logging.FileHandler(os.path.join(carpeta, "monitor.log"))])


def main(argv=None):
    p = argparse.ArgumentParser(description="Monitoreo de red Cisco por RESTCONF")
    p.add_argument("--dispositivos", default="config/dispositivos.yaml")
    p.add_argument("--salida", default="reportes")
    p.add_argument("--sin-webex", action="store_true")
    args = p.parse_args(argv)
    configurar_logging()

    usuario, password = os.environ.get("CISCO_USER"), os.environ.get("CISCO_PASSWORD")
    if not usuario or not password:
        LOG.error("Defina CISCO_USER y CISCO_PASSWORD como variables de entorno")
        return 2
    try:
        dispositivos = cargar_dispositivos(args.dispositivos)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        LOG.error("No se pudo leer la lista de dispositivos: %s", exc)
        return 2

    verificar = interpretar_verificacion(os.environ.get("RESTCONF_VERIFY"))
    resultados = [consultar_dispositivo(d, usuario, password, verificar) for d in dispositivos]
    analisis = analizar(resultados)

    os.makedirs(args.salida, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    ruta_csv = os.path.join(args.salida, "estado_{}.csv".format(marca))
    ruta_md = os.path.join(args.salida, "estado_{}.md".format(marca))
    exportar_csv(resultados, ruta_csv)
    texto = resumen_markdown(analisis, marca)
    with open(ruta_md, "w", encoding="utf-8") as f:
        f.write(texto + "\n")
    LOG.info("Reportes generados: %s y %s", ruta_csv, ruta_md)

    if not args.sin_webex and os.environ.get("WEBEX_TOKEN"):
        try:
            enviar_mensaje(os.environ["WEBEX_TOKEN"], os.environ.get("WEBEX_ROOM_ID"),
                           texto, archivo=ruta_csv)
        except ErrorWebex as exc:
            LOG.warning("No se notifico a Webex: %s", exc)

    return 1 if (analisis["inalcanzables"] or analisis["caidas"]) else 0


if __name__ == "__main__":
    sys.exit(main())
