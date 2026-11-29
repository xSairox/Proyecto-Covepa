"""Historial con filtros (RF-13, CP27): comprobaciones de los archivos, sin base de datos.

Hallazgo de la prueba en la vista previa: el historial solo filtraba por equipo, técnico y fechas, y el requisito
pide sucursal, equipo, fecha y estado. El comportamiento completo se prueba en pruebas/test_historial_filtros.py."""
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _leer(ruta: str) -> str:
    return (RAIZ / ruta).read_text(encoding="utf-8")


class HistorialConTodosLosFiltros(unittest.TestCase):
    def test_la_vista_filtra_por_sucursal_y_estado(self):
        vista = _leer("mantenciones/views.py")
        self.assertIn('equipo__sucursal_id=int(g["sucursal"])', vista)
        self.assertIn("estado_sync=g[\"estado\"]", vista)
        self.assertIn("paginate_by = 25", vista)

    def test_la_pantalla_ofrece_todos_los_filtros(self):
        plantilla = _leer("templates/mantenciones/historial.html")
        for nombre in ("equipo", "tecnico", "sucursal", "estado", "desde", "hasta"):
            self.assertIn(f'name="{nombre}"', plantilla)


class MensajeDelCorreoRepetido(unittest.TestCase):
    """CP01: en la vista previa el mensaje salía en inglés técnico («Ya existe Usuario con este Correo»)."""

    def test_el_formulario_de_usuarios_tiene_su_propio_mensaje(self):
        formulario = _leer("cuentas/forms.py")
        self.assertIn('"Ya existe un usuario con este correo."', formulario)
