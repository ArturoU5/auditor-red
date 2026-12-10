"""Cliente RESTCONF para routers y switches Cisco IOS-XE.

Consulta el estado de las interfaces (datos operativos) y aplica cambios
de configuracion con PATCH, siempre sobre HTTPS y con tiempo maximo de espera.
"""
import json
import logging
from urllib.parse import quote

import requests

LOG = logging.getLogger("red.restconf")
CABECERAS = {
    "Accept": "application/yang-data+json",
    "Content-Type": "application/yang-data+json",
}


class ErrorRestconf(Exception):
    """Error controlado al hablar con el dispositivo."""


class ClienteRestconf:
    def __init__(self, host, usuario, password, puerto=443,
                 verificar_ssl=True, timeout=10):
        self.host = host
        self.puerto = puerto
        self.usuario = usuario
        self._password = password
        self.verificar_ssl = verificar_ssl
        self.timeout = timeout

    def _url(self, ruta):
        return "https://{}:{}/restconf/data/{}".format(self.host, self.puerto, ruta)

    def _solicitar(self, metodo, ruta, cuerpo=None):
        url = self._url(ruta)
        datos = json.dumps(cuerpo) if cuerpo is not None else None
        try:
            resp = requests.request(
                metodo, url, auth=(self.usuario, self._password),
                headers=CABECERAS, data=datos,
                verify=self.verificar_ssl, timeout=self.timeout)
        except requests.exceptions.SSLError as exc:
            raise ErrorRestconf("{}: certificado SSL invalido ({})".format(self.host, exc))
        except requests.exceptions.Timeout:
            raise ErrorRestconf("{}: tiempo de espera agotado".format(self.host))
        except requests.exceptions.ConnectionError as exc:
            raise ErrorRestconf("{}: sin conexion ({})".format(self.host, exc))
        if resp.status_code == 401:
            raise ErrorRestconf("{}: 401 credenciales invalidas".format(self.host))
        if resp.status_code == 404:
            raise ErrorRestconf("{}: 404 recurso no encontrado ({})".format(self.host, ruta))
        if resp.status_code >= 400:
            raise ErrorRestconf("{}: HTTP {}".format(self.host, resp.status_code))
        return resp

    def estado_interfaces(self):
        """Devuelve una lista de diccionarios con el estado de cada interfaz."""
        resp = self._solicitar("GET", "ietf-interfaces:interfaces-state/interface")
        try:
            lista = resp.json().get("ietf-interfaces:interface", [])
        except ValueError:
            raise ErrorRestconf("{}: la respuesta no es JSON valido".format(self.host))
        return [{
            "nombre": i.get("name", "N/D"),
            "estado_admin": i.get("admin-status", "N/D"),
            "estado_oper": i.get("oper-status", "N/D"),
        } for i in lista]

    def obtener_descripcion(self, interfaz):
        ruta = "ietf-interfaces:interfaces/interface={}".format(quote(interfaz, safe=""))
        resp = self._solicitar("GET", ruta)
        return resp.json().get("ietf-interfaces:interface", {}).get("description", "")

    def configurar_descripcion(self, interfaz, descripcion):
        """Aplica la descripcion con PATCH (merge) sobre ietf-interfaces."""
        ruta = "ietf-interfaces:interfaces/interface={}".format(quote(interfaz, safe=""))
        cuerpo = {"ietf-interfaces:interface": {"name": interfaz,
                                                "description": descripcion}}
        self._solicitar("PATCH", ruta, cuerpo)
        LOG.info("Descripcion de %s actualizada en %s", interfaz, self.host)
