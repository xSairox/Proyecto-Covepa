"""Cuenta de pruebas con acceso a todos los paneles: comando `crear_superusuario` + variable MODO_PRUEBAS."""

from io import StringIO

from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.urls import reverse

from core.permisos import PERFIL_SUPERUSUARIO, PERFILES, SUPERUSUARIO
from cuentas.forms import FormularioUsuario
from cuentas.models import Perfil, Usuario
from inventario.models import Equipo
from inventario.selectors import equipos_visibles
from pruebas.base import CLAVE, BaseTest
from tickets import estados, services
from tickets.models import Ticket

PANELES = (
    "panel", "mas", "tickets:lista", "inventario:lista", "mantenciones:inicio", "mantenciones:registrar",
    "mantenciones:historial", "mantenciones:plantillas", "mantenciones:planes", "auditoria:lista",
    "cuentas:usuarios", "cuentas:perfil",
)


class SuperusuarioDePruebas(BaseTest):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        perfil, _ = Perfil.objects.update_or_create(
            codigo=SUPERUSUARIO,
            defaults={"nombre": PERFIL_SUPERUSUARIO["nombre"], "permisos": PERFIL_SUPERUSUARIO["permisos"]},
        )
        cls.su = Usuario.objects.create_superuser(
            "super@covepa.test", CLAVE, nombre="Super", apellido="Prueba", perfil=perfil
        )

    def iniciar_sesion(self):
        return self.client.post(reverse("cuentas:login"), {"correo": "super@covepa.test", "password": CLAVE})

    def test_no_es_uno_de_los_cinco_perfiles_del_informe(self):
        self.assertNotIn(SUPERUSUARIO, PERFILES)
        self.assertFalse(self.su.perfil.requiere_dos_pasos)

    def test_reune_los_permisos_de_todos_los_perfiles(self):
        todos = {p for datos in PERFILES.values() for p in datos["permisos"]}
        self.assertEqual(set(self.su.perfil.permisos), todos)

    # ------------------------------------------------------------------ el interruptor
    def test_con_el_modo_de_pruebas_apagado_no_puede_iniciar_sesion(self):
        r = self.iniciar_sesion()
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "MODO_PRUEBAS")
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(MODO_PRUEBAS=True)
    def test_con_el_modo_de_pruebas_entra_sin_dos_pasos_y_llega_al_panel(self):
        r = self.iniciar_sesion()
        self.assertEqual(r.status_code, 302)
        self.assertRedirects(self.client.get("/"), reverse("panel"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("panel")).status_code, 200)

    def test_apagar_el_modo_de_pruebas_cierra_la_sesion_abierta(self):
        with override_settings(MODO_PRUEBAS=True):
            self.client.force_login(self.su)
            self.assertEqual(self.client.get(reverse("panel")).status_code, 200)
        r = self.client.get(reverse("panel"))  # modo apagado
        self.assertRedirects(r, reverse("cuentas:login"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    # ------------------------------------------------------------------ alcance
    @override_settings(MODO_PRUEBAS=True)
    def test_abre_todos_los_paneles(self):
        self.client.force_login(self.su)
        for nombre in PANELES:
            with self.subTest(panel=nombre):
                self.assertEqual(self.client.get(reverse(nombre)).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/paquete/").status_code, 200)
        self.assertEqual(self.client.get("/gestion-interna/").status_code, 200)

    @override_settings(MODO_PRUEBAS=True)
    def test_muestra_el_aviso_de_modo_de_pruebas_solo_a_esta_cuenta(self):
        self.client.force_login(self.su)
        self.assertContains(self.client.get(reverse("panel")), "Modo de pruebas")
        otro = self.client_class()
        self.entrar(self.jefa, cliente=otro)
        self.assertNotContains(otro.get(reverse("panel")), "Modo de pruebas")

    @override_settings(MODO_PRUEBAS=True)
    def test_ve_los_equipos_de_todas_las_sucursales(self):
        self.assertEqual(equipos_visibles(self.su).count(), Equipo.objects.count())

    @override_settings(MODO_PRUEBAS=True)
    def test_puede_actuar_como_el_tecnico_asignado_a_un_ticket(self):
        t = services.crear_ticket(self.trabajador, Ticket.FALLA, "No arranca", self.gen)
        services.aprobar(t, self.jefa, self.tecnico)
        services.iniciar(t, self.su)
        self.assertEqual(t.estado, estados.EN_EJECUCION)

    def test_apagado_no_puede_actuar_sobre_tickets(self):
        t = services.crear_ticket(self.trabajador, Ticket.FALLA, "No arranca", self.gen)
        services.aprobar(t, self.jefa, self.tecnico)
        with self.assertRaises(PermissionDenied):
            services.iniciar(t, self.su)

    # ------------------------------------------------------------------ no se puede crear desde la pantalla de usuarios
    def test_el_perfil_de_pruebas_no_se_ofrece_al_crear_usuarios(self):
        self.assertFalse(FormularioUsuario().fields["perfil"].queryset.filter(codigo=SUPERUSUARIO).exists())
        self.entrar(self.jefa)
        antes = Usuario.objects.count()
        r = self.client.post(
            reverse("cuentas:usuario_nuevo"),
            {"nombre": "Ana", "apellido": "Soto", "correo": "ana@covepa.test", "perfil": self.su.perfil_id,
             "sucursal": self.fresia.pk, "empresa_externa": ""},
        )
        self.assertEqual(r.status_code, 200)  # el formulario rechaza el perfil
        self.assertEqual(Usuario.objects.count(), antes)

    # ------------------------------------------------------------------ el comando
    def test_el_comando_crea_restablece_y_desactiva_la_cuenta(self):
        salida = StringIO()
        call_command("crear_superusuario", correo="nueva@covepa.test", clave="Fresia2026ok", stdout=salida)
        cuenta = Usuario.objects.get(correo="nueva@covepa.test")
        self.assertEqual(cuenta.perfil.codigo, SUPERUSUARIO)
        self.assertTrue(cuenta.is_superuser and cuenta.is_staff and cuenta.is_active)
        self.assertTrue(cuenta.check_password("Fresia2026ok"))
        self.assertNotIn("Fresia2026ok", salida.getvalue())  # la contraseña indicada no se vuelve a imprimir

        call_command("crear_superusuario", correo="nueva@covepa.test", clave="Otra2026clave", stdout=StringIO())
        cuenta.refresh_from_db()
        self.assertTrue(cuenta.check_password("Otra2026clave"))

        call_command("crear_superusuario", correo="nueva@covepa.test", desactivar=True, stdout=StringIO())
        cuenta.refresh_from_db()
        self.assertFalse(cuenta.is_active)

    def test_el_comando_genera_una_clave_valida_si_no_se_indica(self):
        salida = StringIO()
        call_command("crear_superusuario", correo="azar@covepa.test", stdout=salida)
        self.assertIn("Contraseña: ", salida.getvalue())
        self.assertIn("MODO_PRUEBAS", salida.getvalue())  # avisa que está inerte mientras el modo esté apagado

    def test_el_comando_no_pisa_una_cuenta_real(self):
        with self.assertRaises(CommandError):
            call_command("crear_superusuario", correo=self.jefa.correo, clave="Fresia2026ok", stdout=StringIO())
        self.jefa.refresh_from_db()
        self.assertEqual(self.jefa.perfil.codigo, "jefatura")

    def test_el_comando_rechaza_una_clave_debil(self):
        with self.assertRaises(CommandError):
            call_command("crear_superusuario", correo="debil@covepa.test", clave="abc", stdout=StringIO())
