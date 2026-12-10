"""Aplica un cambio de configuracion por RESTCONF y lo notifica en Webex."""
import argparse
import logging
import os
import sys

from cisco_restconf import ClienteRestconf, ErrorRestconf
from monitor import interpretar_verificacion
from webex import ErrorWebex, enviar_mensaje

LOG = logging.getLogger("red.configurar")


def main(argv=None):
    p = argparse.ArgumentParser(description="Cambiar la descripcion de una interfaz")
    p.add_argument("--host", required=True)
    p.add_argument("--interfaz", required=True)
    p.add_argument("--descripcion", required=True)
    p.add_argument("--dry-run", action="store_true", help="solo muestra el cambio")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    usuario, password = os.environ.get("CISCO_USER"), os.environ.get("CISCO_PASSWORD")
    if not usuario or not password:
        LOG.error("Defina CISCO_USER y CISCO_PASSWORD")
        return 2
    verificar = interpretar_verificacion(os.environ.get("RESTCONF_VERIFY"))
    cliente = ClienteRestconf(args.host, usuario, password, verificar_ssl=verificar)
    try:
        antes = cliente.obtener_descripcion(args.interfaz)
        LOG.info("Descripcion actual de %s: %r", args.interfaz, antes)
        if args.dry_run:
            LOG.info("[dry-run] se cambiaria a %r", args.descripcion)
            return 0
        cliente.configurar_descripcion(args.interfaz, args.descripcion)
        despues = cliente.obtener_descripcion(args.interfaz)
    except ErrorRestconf as exc:
        LOG.error("%s", exc)
        return 1
    ok = despues == args.descripcion
    LOG.info("Verificacion posterior: %s", "correcta" if ok else "NO coincide")
    if os.environ.get("WEBEX_TOKEN"):
        msg = "**Cambio de configuracion** en {} / {}\n- Antes: {}\n- Despues: {}".format(
            args.host, args.interfaz, antes or "(vacia)", despues)
        try:
            enviar_mensaje(os.environ["WEBEX_TOKEN"], os.environ.get("WEBEX_ROOM_ID"), msg)
        except ErrorWebex as exc:
            LOG.warning("No se notifico a Webex: %s", exc)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
