"""Consultas a la base de datos por página, antes y después de select_related (informe, sección 6.3).

Respalda la columna «Consultas por página» de la Tabla 11. Se corre con:

    python manage.py test pruebas.test_consultas_por_pagina

Usa la base de datos de pruebas de Django, que se crea y se borra sola: no toca Neon ni datos reales.

Cómo mide:
  * «Después» es el código tal como está, con select_related.
  * «Antes» es el mismo código y las mismas pantallas con select_related y prefetch_related desactivados
    en toda la petición: cada dato relacionado se pide con una consulta propia (el problema N+1).
  * Cada página se pide una vez para calentar cachés y se cuenta la segunda petición.
  * No se cuentan SAVEPOINT, RELEASE ni ROLLBACK TO: no son consultas de datos.
  * Los datos llenan la página (25 filas en historial y auditoría, 8 por bloque en el panel), que es el caso
    en que el problema N+1 se nota.
"""

import re
from collections import Counter
from datetime import timedelta
from unittest import mock

from django.db import connection
from django.db.models import QuerySet
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from auditoria import services as aud
from auditoria.models import Auditoria
from inventario.models import Equipo
from mantenciones.models import PlanMantencion, RegistroMantencion
from pruebas.base import BaseTest
from tickets import estados
from tickets.models import Ticket

SAVEPOINTS = re.compile(r"^(SAVEPOINT|RELEASE SAVEPOINT|ROLLBACK TO SAVEPOINT)\b", re.IGNORECASE)


def sin_relaciones(self, *args, **kwargs):
    """Sustituye a select_related y prefetch_related: devuelve el mismo queryset, sin traer nada extra."""
    return self


def forma(sql: str) -> str:
    """La consulta sin sus valores, para agrupar las repetidas."""
    return re.sub(r"\s+", " ", re.sub(r"'[^']*'|\b\d+\b", "?", sql))


class ConsultasPorPagina(BaseTest):
    def preparar_datos(self):
        ahora, hoy = timezone.now(), timezone.localdate()
        equipos = [self.gen] + [
            Equipo.objects.create(nombre=f"Generador {i}", categoria=self.cat_gen, sucursal=self.fresia)
            for i in range(1, 12)
        ]
        # Historial y hoja de vida: 30 mantenciones del mismo equipo, de dos técnicos
        RegistroMantencion.objects.bulk_create(
            RegistroMantencion(
                equipo=self.gen, tecnico=(self.tecnico, self.tecnico2)[i % 2], plantilla=self.plantilla,
                version_plantilla=1, inicio=ahora - timedelta(hours=i + 1),
                termino=ahora - timedelta(hours=i + 1) + timedelta(minutes=20),
            )
            for i in range(30)
        )
        # Panel: 10 planes vencidos y 10 que vencen en 3 días, en 10 equipos distintos
        planes = []
        for equipo in equipos[:10]:
            for actividad, dias in (("Revisión semanal", 60), ("Cambio de filtros", 27)):
                planes.append(PlanMantencion(
                    equipo=equipo, plantilla=self.plantilla, actividad=actividad, frecuencia_dias=30,
                    ultima_fecha=hoy - timedelta(days=dias),
                ))
        PlanMantencion.objects.bulk_create(planes)
        # Panel: 10 tickets por aprobar y 10 por cerrar
        Ticket.objects.bulk_create(
            Ticket(tipo=Ticket.FALLA, descripcion="Falla de prueba", estado=estado, equipo=equipos[i % 5],
                   solicitante=self.trabajador, tecnico=self.tecnico if estado == estados.REALIZADO else None)
            for estado in (estados.PENDIENTE, estados.REALIZADO)
            for i in range(10)
        )
        # Auditoría: 40 eventos de seis usuarios distintos
        usuarios = [self.jefa, self.auditor, self.tecnico, self.tecnico2, self.externo, self.trabajador]
        Auditoria.objects.bulk_create(
            Auditoria(usuario=usuarios[i % 6], accion=aud.EQUIPO_CREADO, entidad="equipo",
                      entidad_id=str(i), fecha=ahora - timedelta(minutes=i))
            for i in range(40)
        )
        return hoy

    def pedir(self, url):
        """Devuelve las consultas de datos que hace una petición a `url`."""
        self.client.get(url)  # calentamiento: llena cachés internas de Django
        with CaptureQueriesContext(connection) as capturadas:
            respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200, url)
        return [q["sql"] for q in capturadas.captured_queries if not SAVEPOINTS.match(q["sql"])]

    def test_consultas_por_pagina_antes_y_despues(self):
        hoy = self.preparar_datos()
        self.entrar(self.jefa)
        paginas = [
            ("Hoja de vida de un equipo", reverse("inventario:detalle", args=[self.gen.pk])),
            ("Historial de un equipo", reverse("mantenciones:historial") + f"?equipo={self.gen.codigo}"),
            ("Panel de la jefatura", reverse("panel")),
            ("Auditoría filtrada por fecha",
             reverse("auditoria:lista") + f"?desde={hoy - timedelta(days=1):%Y-%m-%d}&hasta={hoy:%Y-%m-%d}"),
        ]
        despues = {nombre: self.pedir(url) for nombre, url in paginas}
        with mock.patch.object(QuerySet, "select_related", sin_relaciones), \
                mock.patch.object(QuerySet, "prefetch_related", sin_relaciones):
            antes = {nombre: self.pedir(url) for nombre, url in paginas}

        print("\n\nConsultas a la base de datos por página (sin SAVEPOINT; página completa)")
        print("Datos de prueba: 30 mantenciones de un equipo, 20 planes, 20 tickets y 40 eventos\n")
        print(f"{'Página':<32}{'Antes':>8}{'Después':>10}")
        for nombre, _ in paginas:
            print(f"{nombre:<32}{len(antes[nombre]):>8}{len(despues[nombre]):>10}")
        print("\nConsulta que más se repite en «antes»:")
        for nombre, _ in paginas:
            consulta, veces = Counter(forma(s) for s in antes[nombre]).most_common(1)[0]
            print(f"  {nombre}: {veces} veces · {consulta[:100]}")
        print()

        for nombre, _ in paginas:
            self.assertLessEqual(len(despues[nombre]), len(antes[nombre]), nombre)
