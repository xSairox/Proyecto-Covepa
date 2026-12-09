"""Historial de mantenciones con filtros (RF-13, CP27): sucursal, equipo, técnico, fecha y estado, paginado de 25 en 25."""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from core.permisos import JEFATURA
from mantenciones.models import RegistroMantencion
from pruebas.base import BaseTest


class FiltrosDelHistorial(BaseTest):
    def setUp(self):
        super().setUp()
        # Jefatura sin sucursal asignada: ve las de todas las sucursales
        self.jefa_global = self.usuario("global@covepa.cl", JEFATURA, None)
        self.entrar(self.jefa_global)

    def registro(self, equipo, estado=RegistroMantencion.SINCRONIZADO, hace_dias=0, tecnico=None):
        inicio = timezone.now() - timedelta(days=hace_dias)
        return RegistroMantencion.objects.create(
            equipo=equipo, tecnico=tecnico or self.tecnico, plantilla=self.plantilla, version_plantilla=1,
            inicio=inicio, termino=inicio + timedelta(minutes=5), estado_sync=estado,
        )

    def ids(self, **filtros):
        respuesta = self.client.get(reverse("mantenciones:historial"), filtros)
        self.assertEqual(respuesta.status_code, 200)
        return {str(r.pk) for r in respuesta.context["registros"]}

    def test_filtra_por_sucursal(self):
        en_fresia, en_pm = self.registro(self.gen), self.registro(self.gen_otra)
        self.assertEqual(self.ids(sucursal=self.fresia.pk), {str(en_fresia.pk)})
        self.assertEqual(self.ids(sucursal=self.otra.pk), {str(en_pm.pk)})
        self.assertEqual(self.ids(), {str(en_fresia.pk), str(en_pm.pk)})

    def test_el_filtro_de_sucursal_solo_aparece_si_el_usuario_ve_mas_de_una(self):
        self.registro(self.gen)
        self.registro(self.gen_otra)
        self.assertContains(self.client.get(reverse("mantenciones:historial")), 'name="sucursal"')
        self.entrar(self.jefa)  # jefatura de Fresia: solo ve su sucursal
        self.assertNotContains(self.client.get(reverse("mantenciones:historial")), 'name="sucursal"')

    def test_filtra_por_equipo_tecnico_estado_y_fecha(self):
        a = self.registro(self.gen, hace_dias=0, tecnico=self.tecnico)
        b = self.registro(self.ups, hace_dias=10, tecnico=self.tecnico2, estado=RegistroMantencion.ERROR)
        self.assertEqual(self.ids(equipo=self.ups.codigo), {str(b.pk)})
        self.assertEqual(self.ids(tecnico=self.tecnico2.pk), {str(b.pk)})
        self.assertEqual(self.ids(estado=RegistroMantencion.ERROR), {str(b.pk)})
        self.assertEqual(self.ids(estado=RegistroMantencion.SINCRONIZADO), {str(a.pk)})
        desde = (timezone.localdate() - timedelta(days=2)).isoformat()
        self.assertEqual(self.ids(desde=desde), {str(a.pk)})
        self.assertEqual(self.ids(hasta=desde), {str(b.pk)})

    def test_un_valor_de_estado_inventado_se_ignora(self):
        a = self.registro(self.gen)
        self.assertEqual(self.ids(estado="inventado"), {str(a.pk)})

    def test_se_pagina_de_25_en_25_y_los_filtros_se_conservan(self):
        for _ in range(27):
            self.registro(self.gen)
        self.registro(self.ups)
        pagina1 = self.client.get(reverse("mantenciones:historial"), {"equipo": self.gen.codigo})
        self.assertEqual(len(pagina1.context["registros"]), 25)
        self.assertContains(pagina1, "equipo=" + self.gen.codigo)  # el enlace «Siguiente» conserva el filtro
        pagina2 = self.client.get(reverse("mantenciones:historial"), {"equipo": self.gen.codigo, "page": 2})
        self.assertEqual(len(pagina2.context["registros"]), 2)
