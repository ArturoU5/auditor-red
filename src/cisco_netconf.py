"""Alternativa NETCONF (ncclient) para cambiar la descripcion de una interfaz."""
from xml.sax.saxutils import escape

PLANTILLA = (
    '<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">'
    '<interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">'
    "<interface><name>{nombre}</name><description>{desc}</description></interface>"
    "</interfaces></config>"
)


def construir_config(interfaz, descripcion):
    return PLANTILLA.format(nombre=escape(interfaz), desc=escape(descripcion))


def configurar_descripcion_netconf(host, usuario, password, interfaz,
                                   descripcion, puerto=830, verificar_hostkey=True):
    from ncclient import manager  # importacion diferida: solo si se usa NETCONF
    with manager.connect(host=host, port=puerto, username=usuario,
                         password=password, hostkey_verify=verificar_hostkey,
                         timeout=15) as m:
        return m.edit_config(target="running",
                             config=construir_config(interfaz, descripcion))
