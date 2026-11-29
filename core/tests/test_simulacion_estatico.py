"""Interruptor «Simular sin conexión»: comprobaciones de los archivos, sin base de datos ni navegador.

El comportamiento completo (encender, registrar sin conexión, volver la señal) se probó en un Chromium real contra un
servidor que imita la app; estas pruebas cuidan que nadie rompa las piezas que lo hacen seguro en producción.
"""
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _leer(ruta: str) -> str:
    return (RAIZ / ruta).read_text(encoding="utf-8")


class SoloEnServidoresDePrueba(unittest.TestCase):
    def test_el_service_worker_arranca_apagado_y_solo_acepta_la_orden_en_modo_pruebas(self):
        sw = _leer("core/pwa/sw.js")
        self.assertIn("const MODO_PRUEBAS = '__MODO_PRUEBAS__' === 'true';", sw)
        self.assertIn("let simulado = MODO_PRUEBAS ? null : false;", sw)
        self.assertRegex(sw, r"datos\.tipo === 'simular' && MODO_PRUEBAS")
        # la simulación solo entra en el manejo de peticiones si el servidor es de pruebas y el ajuste no está apagado
        self.assertIn("if (MODO_PRUEBAS && simulado !== false)", sw)

    def test_el_ajuste_vive_en_un_cache_que_se_renueva_con_cada_version(self):
        sw = _leer("core/pwa/sw.js")
        self.assertIn("const CACHE_AJUSTES = `covepa-ajustes-${VERSION}`;", sw)
        self.assertRegex(sw, r"vigentes = new Set\(\[[^\]]*CACHE_AJUSTES")

    def test_la_vista_reemplaza_el_marcador_segun_el_ajuste_del_servidor(self):
        vista = _leer("core/views.py")
        self.assertIn('.replace("__MODO_PRUEBAS__", "true" if modo_pruebas() else "false")', vista)

    def test_el_interruptor_solo_se_dibuja_con_modo_de_pruebas(self):
        base = _leer("templates/base.html")
        self.assertIn("{% elif modo_pruebas %}", base)
        incluidos = [m.start() for m in re.finditer(r'{% include "partials/simular_conexion.html" %}', base)]
        self.assertEqual(len(incluidos), 2)  # la cuenta de pruebas y los demás perfiles
        antes = base[: incluidos[0]]
        self.assertLess(antes.rfind("{% if es_cuenta_de_pruebas %}"), incluidos[0])
        self.assertIn("data-simular-sin-conexion", _leer("templates/partials/simular_conexion.html"))

    def test_las_dos_bases_declaran_si_es_servidor_de_pruebas(self):
        for plantilla in ("templates/base.html", "templates/base_ingreso.html"):
            self.assertIn('data-modo-pruebas="{% if modo_pruebas %}1{% else %}0{% endif %}"', _leer(plantilla), plantilla)

    def test_el_dato_llega_a_las_plantillas_desde_un_context_processor(self):
        self.assertIn("core.context_processors.pruebas", _leer("config/settings.py"))
        self.assertRegex(_leer("core/context_processors.py"), r'def pruebas\(request\):[\s\S]*"modo_pruebas": modo_pruebas\(\)')

    def test_produccion_borra_un_ajuste_olvidado_y_una_pagina_sin_dato_no_lo_toca(self):
        js = _leer("static/js/app.js")
        self.assertIn("cuerpo.dataset.modoPruebas === '0'", js)
        self.assertIn("let simulado = COVEPA.cfg.modoPruebas && guardado();", js)
        self.assertIn("const interruptor = COVEPA.cfg.modoPruebas ?", js)


class LaAppPreguntaPorLaConexionEnUnSoloLugar(unittest.TestCase):
    def test_ningun_script_usa_navigator_online_salvo_la_definicion(self):
        for archivo in sorted((RAIZ / "static/js").glob("*.js")):
            for n, linea in enumerate(archivo.read_text(encoding="utf-8").splitlines(), start=1):
                if "navigator.onLine" not in linea or linea.strip().startswith("//"):
                    continue
                permitida = archivo.name == "app.js" and (
                    "COVEPA.enLinea = " in linea or "new Event('online')" in linea or "else if (navigator.onLine)" in linea
                )
                self.assertTrue(permitida, f"{archivo.name}:{n} usa navigator.onLine; usa COVEPA.enLinea()")

    def test_los_scripts_usan_la_funcion_comun(self):
        for nombre in ("sync.js", "registrar.js", "ticket_realizar.js"):
            self.assertIn("COVEPA.enLinea()", _leer(f"static/js/{nombre}"), nombre)


class PantallasGuardadasConSusArchivos(unittest.TestCase):
    def test_al_precargar_una_pantalla_tambien_se_guardan_sus_archivos_estaticos(self):
        # Hallazgo de la prueba en la vista previa: una pantalla precargada pero nunca abierta con señal
        # (p. ej. «Registrar mantención») se guardaba sin su JavaScript y, sin conexión, se abría vacía.
        sw = _leer("core/pwa/sw.js")
        cuerpo = sw.split("async function guardarPaginas(rutas)")[1].split("self.addEventListener('install'")[0]
        self.assertIn("cache.put(ruta, r)", cuerpo)
        self.assertIn("guardarRecursos(", cuerpo)
        self.assertIn(r"\/static\/", cuerpo)  # la expresión regular que extrae los archivos del HTML
