"""Salvaguardas de la cuenta de pruebas y de la auditoría de tickets, comprobadas sin Django."""

import ast
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _leer(ruta: str) -> str:
    return (RAIZ / ruta).read_text(encoding="utf-8")


class CuentaDePruebas(unittest.TestCase):
    def test_el_modo_de_pruebas_esta_apagado_por_defecto(self):
        self.assertRegex(_leer("config/settings.py"), r'MODO_PRUEBAS = env_bool\("MODO_PRUEBAS", False\)')

    def test_no_es_uno_de_los_cinco_perfiles_ni_exige_dos_pasos(self):
        arbol = ast.parse(_leer("core/permisos.py"))
        asignaciones = {
            objetivo.id: nodo.value
            for nodo in arbol.body
            if isinstance(nodo, ast.Assign)
            for objetivo in nodo.targets
            if isinstance(objetivo, ast.Name)
        }
        claves = {k.id for k in asignaciones["PERFILES"].keys if isinstance(k, ast.Name)}
        self.assertEqual(len(claves), 5)
        self.assertNotIn("SUPERUSUARIO", claves)
        elementos = {e.id for e in asignaciones["PERFILES_2FA"].elts if isinstance(e, ast.Name)}
        self.assertNotIn("SUPERUSUARIO", elementos)

    def test_los_controles_de_acceso_pasan_por_tiene_acceso(self):
        self.assertEqual(_leer("core/permisos.py").count("not tiene_acceso("), 2)  # decorador y mixin
        self.assertIn("not tiene_acceso(", _leer("mantenciones/api.py"))

    def test_el_middleware_cierra_la_sesion_si_se_apaga_el_modo_de_pruebas(self):
        middleware = _leer("core/middleware.py")
        self.assertRegex(middleware, r"codigo == SUPERUSUARIO and not modo_pruebas\(\):\s+.*\n\s+logout\(request\)")

    def test_el_login_rechaza_la_cuenta_con_el_modo_apagado(self):
        self.assertRegex(_leer("cuentas/forms.py"), r"codigo_perfil\(usuario\) == SUPERUSUARIO and not modo_pruebas\(\)")

    def test_la_pantalla_de_usuarios_no_ofrece_el_perfil_de_pruebas(self):
        self.assertIn("Perfil.objects.exclude(codigo=SUPERUSUARIO)", _leer("cuentas/forms.py"))

    def test_el_comando_no_trae_contrasenas_escritas(self):
        comando = _leer("core/management/commands/crear_superusuario.py")
        self.assertIsNone(re.search(r"""(?i)(clave|password|contrasena)\w*\s*=\s*["'][A-Za-z0-9]{8,}["']""", comando))
        self.assertIn("secrets.choice", comando)

    def test_el_aviso_de_modo_de_pruebas_esta_en_la_plantilla_base(self):
        base = _leer("templates/base.html")
        self.assertIn("{% if es_cuenta_de_pruebas %}", base)
        self.assertIn("Modo de pruebas", base)

    def test_la_barra_de_la_cuenta_de_pruebas_incluye_equipos_y_terreno(self):
        fuente = _leer("core/context_processors.py")
        bloque = fuente[fuente.index("SUPERUSUARIO: ["):fuente.index("\n}\n", fuente.index("SUPERUSUARIO: ["))]
        for ruta in ("panel", "mantenciones:inicio", "inventario:lista", "tickets:lista", "mas"):
            self.assertIn(f'"{ruta}"', bloque)

    def test_el_correo_por_defecto_no_es_del_cliente(self):
        self.assertIn('CORREO_POR_DEFECTO = "superusuario@covepa.test"', _leer("core/management/commands/crear_superusuario.py"))


class IngresoConSegundoPasoPendiente(unittest.TestCase):
    def test_la_pantalla_de_ingreso_no_esta_bloqueada_por_el_segundo_paso(self):
        """Quien dejó el 2FA a medias debe poder volver al ingreso y entrar con otra cuenta."""
        arbol = ast.parse(_leer("core/middleware.py"))
        libres = next(
            ast.literal_eval(n.value) for n in arbol.body
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "_RUTAS_LIBRES_2FA"
        )
        self.assertIn("/cuentas/login/", libres)
        self.assertIn("/cuentas/logout/", libres)
        self.assertNotIn("/panel/", libres)

    def test_la_vista_de_ingreso_descarta_la_sesion_a_medias_y_procesa_los_post(self):
        vista = _leer("cuentas/views.py")
        cuerpo = vista[vista.index("class LoginView"):vista.index("def get_form_kwargs")]
        self.assertIn('request.method == "GET"', cuerpo)
        self.assertIn("logout(request)", cuerpo)


class AuditoriaDeTickets(unittest.TestCase):
    def test_toda_accion_atomica_audita_las_denegaciones_fuera_de_la_transaccion(self):
        """Si el registro de "acceso denegado" se escribe dentro de la transacción, el error lo deshace."""
        arbol = ast.parse(_leer("tickets/services.py"))
        revisadas = 0
        for nodo in arbol.body:
            if not isinstance(nodo, ast.FunctionDef):
                continue
            decoradores = [ast.unparse(d) for d in nodo.decorator_list]
            if "transaction.atomic" in decoradores:
                revisadas += 1
                self.assertIn("_audita_denegaciones", decoradores, f"{nodo.name} no audita las denegaciones")
                self.assertLess(decoradores.index("_audita_denegaciones"), decoradores.index("transaction.atomic"))
        self.assertGreaterEqual(revisadas, 7)

    def test_los_helpers_de_permiso_no_escriben_la_auditoria_dentro_de_la_transaccion(self):
        fuente = _leer("tickets/services.py")
        cuerpo = fuente[fuente.index("def _exigir_permiso"):fuente.index("def _cambiar_estado")]
        self.assertNotIn("auditoria.registrar(", cuerpo)


if __name__ == "__main__":
    unittest.main()
