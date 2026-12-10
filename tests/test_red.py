import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import cisco_netconf  # noqa: E402
import monitor  # noqa: E402
from cisco_restconf import ClienteRestconf, ErrorRestconf  # noqa: E402
from webex import ErrorWebex, enviar_mensaje  # noqa: E402


def respuesta(codigo=200, cuerpo=None):
    r = mock.Mock()
    r.status_code = codigo
    r.json.return_value = cuerpo if cuerpo is not None else {}
    return r


INTERFACES = {"ietf-interfaces:interface": [
    {"name": "GigabitEthernet1", "admin-status": "up", "oper-status": "up"},
    {"name": "GigabitEthernet2", "admin-status": "up", "oper-status": "down"},
    {"name": "GigabitEthernet3", "admin-status": "down", "oper-status": "down"},
]}


class PruebasRestconf(unittest.TestCase):
    def setUp(self):
        self.c = ClienteRestconf("10.0.0.1", "u", "p")

    @mock.patch("cisco_restconf.requests.request")
    def test_estado_interfaces(self, rq):
        rq.return_value = respuesta(200, INTERFACES)
        ifs = self.c.estado_interfaces()
        self.assertEqual(len(ifs), 3)
        self.assertTrue(rq.call_args[0][1].startswith("https://"))
        self.assertTrue(rq.call_args[1]["verify"])
        self.assertIn("timeout", rq.call_args[1])

    @mock.patch("cisco_restconf.requests.request")
    def test_401(self, rq):
        rq.return_value = respuesta(401)
        with self.assertRaises(ErrorRestconf):
            self.c.estado_interfaces()

    @mock.patch("cisco_restconf.requests.request",
                side_effect=requests.exceptions.Timeout())
    def test_timeout(self, rq):
        with self.assertRaises(ErrorRestconf):
            self.c.estado_interfaces()

    @mock.patch("cisco_restconf.requests.request",
                side_effect=requests.exceptions.SSLError("x"))
    def test_ssl(self, rq):
        with self.assertRaises(ErrorRestconf):
            self.c.estado_interfaces()

    @mock.patch("cisco_restconf.requests.request")
    def test_patch_codifica_interfaz(self, rq):
        rq.return_value = respuesta(204)
        self.c.configurar_descripcion("GigabitEthernet0/0/1", "WAN")
        self.assertEqual(rq.call_args[0][0], "PATCH")
        self.assertIn("interface=GigabitEthernet0%2F0%2F1", rq.call_args[0][1])
        cuerpo = json.loads(rq.call_args[1]["data"])
        self.assertEqual(cuerpo["ietf-interfaces:interface"]["description"], "WAN")


class PruebasMonitor(unittest.TestCase):
    def test_analizar_detecta_caidas(self):
        res = [{"nombre": "r1", "host": "h", "alcanzable": True, "error": "",
                "interfaces": [{"nombre": "G1", "estado_admin": "up", "estado_oper": "up"},
                               {"nombre": "G2", "estado_admin": "up", "estado_oper": "down"},
                               {"nombre": "G3", "estado_admin": "down", "estado_oper": "down"}]},
               {"nombre": "r2", "host": "h2", "alcanzable": False, "error": "x", "interfaces": []}]
        a = monitor.analizar(res)
        self.assertEqual(a["interfaces_up"], 1)
        self.assertEqual(a["caidas"], [{"dispositivo": "r1", "interfaz": "G2"}])
        self.assertEqual(a["inalcanzables"], ["r2"])
        self.assertIn("r2", monitor.resumen_markdown(a, "hoy"))

    def test_exportar_csv(self):
        res = [{"nombre": "r1", "host": "h", "alcanzable": True, "error": "",
                "interfaces": [{"nombre": "G1", "estado_admin": "up", "estado_oper": "up"}]}]
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "a.csv")
            monitor.exportar_csv(res, ruta)
            self.assertEqual(len(open(ruta).read().strip().splitlines()), 2)

    def test_verificacion(self):
        self.assertTrue(monitor.interpretar_verificacion(None))
        self.assertFalse(monitor.interpretar_verificacion("false"))
        self.assertEqual(monitor.interpretar_verificacion("/ca.pem"), "/ca.pem")

    def test_main_sin_credenciales(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(monitor.main(["--sin-webex"]), 2)

    @mock.patch("monitor.enviar_mensaje")
    @mock.patch("cisco_restconf.requests.request")
    def test_main_completo(self, rq, envio):
        rq.return_value = respuesta(200, INTERFACES)
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "d.yaml")
            open(cfg, "w").write("dispositivos:\n  - {nombre: r1, host: 10.0.0.1}\n")
            env = {"CISCO_USER": "u", "CISCO_PASSWORD": "p", "WEBEX_TOKEN": "t",
                   "WEBEX_ROOM_ID": "r"}
            previo = os.getcwd()
            try:
                with mock.patch.dict(os.environ, env, clear=True):
                    os.chdir(d)
                    codigo = monitor.main(["--dispositivos", cfg, "--salida", d])
            finally:
                os.chdir(previo)
            self.assertEqual(codigo, 1)  # hay una interfaz caida
            self.assertTrue(envio.called)


class PruebasWebex(unittest.TestCase):
    @mock.patch("webex.requests.post")
    def test_envio_ok(self, post):
        post.return_value = respuesta(200, {"id": "1"})
        enviar_mensaje("tok", "sala", "hola")
        self.assertEqual(post.call_args[1]["headers"]["Authorization"], "Bearer tok")

    @mock.patch("webex.requests.post")
    def test_error_http(self, post):
        post.return_value = respuesta(401)
        with self.assertRaises(ErrorWebex):
            enviar_mensaje("tok", "sala", "hola")

    def test_sin_token(self):
        with self.assertRaises(ErrorWebex):
            enviar_mensaje("", "sala", "hola")


class PruebasNetconf(unittest.TestCase):
    def test_xml_escapa(self):
        xml = cisco_netconf.construir_config("Gi1", "a<b>&c")
        self.assertIn("a&lt;b&gt;&amp;c", xml)


if __name__ == "__main__":
    unittest.main()
