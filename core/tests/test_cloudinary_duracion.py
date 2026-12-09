"""Duración del video según Cloudinary (CP09, D-01 y H-06), sin red ni Django.

Hallazgo de la prueba en la vista previa: la API de administración de Cloudinary no informa la duración de un video si
no se pide `media_metadata`, así que todo video quedaba rechazado con «No se pudo determinar la duración». Los demás
tests usan un doble de Cloudinary que sí devuelve la duración, por eso no lo habían detectado.
Aquí se reemplaza el SDK por uno falso que, como el real, solo informa la duración cuando se pide `media_metadata`."""
import sys
import types
import unittest
from unittest import mock

from core.cloudinary_service import ActivoInvalido, CloudinaryReal

POLITICAS = {"FOTO_MAX_MB": 10, "VIDEO_MAX_MB": 100, "VIDEO_MAX_SEG": 30}


class _ErrorCloudinary(Exception):
    pass


def _sdk_falso(duracion):
    """Módulos `cloudinary`, `cloudinary.api` y `cloudinary.exceptions` mínimos."""
    llamadas = []
    raiz = types.ModuleType("cloudinary")
    raiz.config = lambda **kw: None
    api = types.ModuleType("cloudinary.api")

    def call_api(metodo, uri, params, **opciones):
        llamadas.append((metodo, list(uri), dict(params)))
        datos = {"bytes": 5000, "secure_url": "https://res.cloudinary.com/x/video/upload/v1/covepa/pruebas/v.mp4", "format": "mp4"}
        if params.get("media_metadata") == "true":
            datos["duration"] = duracion
        return datos

    def resource(public_id, **opciones):
        llamadas.append(("resource", public_id, dict(opciones)))
        return {"bytes": 5000, "secure_url": "https://res.cloudinary.com/x/image/upload/v1/covepa/pruebas/f.jpg", "format": "jpg"}

    api.call_api, api.resource = call_api, resource
    errores = types.ModuleType("cloudinary.exceptions")
    errores.Error = _ErrorCloudinary
    raiz.api, raiz.exceptions = api, errores
    return {"cloudinary": raiz, "cloudinary.api": api, "cloudinary.exceptions": errores}, llamadas


def _servicio():
    return CloudinaryReal("nube", "clave", "secreto", "covepa/pruebas", POLITICAS)


class DuracionDelVideo(unittest.TestCase):
    def test_pide_la_duracion_y_acepta_un_video_corto(self):
        modulos, llamadas = _sdk_falso(12.0)
        with mock.patch.dict(sys.modules, modulos):
            real = _servicio().verificar_activo("covepa/pruebas/v", "video")
        self.assertEqual(real.duracion_seg, 12.0)
        self.assertEqual(llamadas[0][2], {"media_metadata": "true"})
        self.assertEqual(llamadas[0][1], ["resources", "video", "upload", "covepa/pruebas/v"])

    def test_un_video_de_mas_de_30_segundos_excede_el_limite(self):
        modulos, _ = _sdk_falso(33.0)
        with mock.patch.dict(sys.modules, modulos):
            with self.assertRaises(ActivoInvalido) as cm:
                _servicio().verificar_activo("covepa/pruebas/v", "video")
        self.assertTrue(cm.exception.excede_limite)  # es lo que dispara el borrado en Cloudinary
        self.assertIn("30 segundos", str(cm.exception))

    def test_sin_duracion_se_rechaza_pero_no_se_borra(self):
        modulos, _ = _sdk_falso(None)
        with mock.patch.dict(sys.modules, modulos):
            with self.assertRaises(ActivoInvalido) as cm:
                _servicio().verificar_activo("covepa/pruebas/v", "video")
        self.assertFalse(cm.exception.excede_limite)

    def test_la_foto_no_pide_metadatos_de_video(self):
        modulos, llamadas = _sdk_falso(None)
        with mock.patch.dict(sys.modules, modulos):
            real = _servicio().verificar_activo("covepa/pruebas/f", "foto")
        self.assertIsNone(real.duracion_seg)
        self.assertEqual(llamadas[0][0], "resource")
