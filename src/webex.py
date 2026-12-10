"""Integracion con la API de Webex (mensajes y adjuntos en una sala)."""
import logging
import os

import requests

LOG = logging.getLogger("red.webex")
API_MENSAJES = "https://webexapis.com/v1/messages"


class ErrorWebex(Exception):
    """Error al enviar el mensaje a Webex."""


def enviar_mensaje(token, sala_id, markdown, archivo=None, timeout=10):
    """Publica un mensaje (y opcionalmente un archivo) en la sala indicada."""
    if not token or not sala_id:
        raise ErrorWebex("Falta WEBEX_TOKEN o WEBEX_ROOM_ID")
    cabeceras = {"Authorization": "Bearer {}".format(token)}
    datos = {"roomId": sala_id, "markdown": markdown}
    try:
        if archivo:
            with open(archivo, "rb") as f:
                resp = requests.post(
                    API_MENSAJES, headers=cabeceras, data=datos, timeout=timeout,
                    files={"files": (os.path.basename(archivo), f, "text/csv")})
        else:
            resp = requests.post(API_MENSAJES, headers=cabeceras,
                                 json=datos, timeout=timeout)
    except requests.exceptions.RequestException as exc:
        raise ErrorWebex("No se pudo contactar a Webex: {}".format(exc))
    if resp.status_code not in (200, 201):
        raise ErrorWebex("Webex respondio HTTP {}".format(resp.status_code))
    LOG.info("Mensaje enviado a Webex")
    return resp.json()
