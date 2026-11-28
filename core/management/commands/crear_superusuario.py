"""Crea (o restablece) la cuenta de pruebas con acceso a todos los paneles.

Uso:
    python manage.py crear_superusuario                   # pide la contraseña (o genera una si la dejas vacía)
    python manage.py crear_superusuario --correo yo@covepa.test --clave "MiClave2026ok"
    python manage.py crear_superusuario --desactivar      # al terminar las pruebas

La cuenta reúne los permisos de jefatura, técnico, trabajador y auditor, entra sin verificación en dos pasos y
también abre la administración interna. Solo funciona mientras el servidor tenga MODO_PRUEBAS=True; sin esa
variable es una cuenta inerte. La contraseña nunca está escrita en el código: se pide, se recibe por --clave
(o por la variable SUPERUSUARIO_CLAVE) o se genera al azar y se muestra una sola vez.
"""

import getpass
import os
import secrets
import string
import sys

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from auditoria import services as auditoria
from core.permisos import PERFIL_SUPERUSUARIO, SUPERUSUARIO, modo_pruebas
from cuentas.models import Perfil, Usuario

CORREO_POR_DEFECTO = "superusuario@covepa.test"


def _clave_aleatoria() -> str:
    alfabeto = string.ascii_letters + string.digits
    while True:
        clave = "".join(secrets.choice(alfabeto) for _ in range(16))
        if any(c.isdigit() for c in clave) and any(c.isalpha() for c in clave):
            return clave


class Command(BaseCommand):
    help = "Crea o restablece la cuenta de pruebas con acceso a todos los paneles (requiere MODO_PRUEBAS=True para usarla)."

    def add_arguments(self, parser):
        parser.add_argument("--correo", default=CORREO_POR_DEFECTO, help=f"Por defecto {CORREO_POR_DEFECTO}.")
        parser.add_argument("--clave", help="Contraseña. Si falta: variable SUPERUSUARIO_CLAVE, se pide o se genera.")
        parser.add_argument("--desactivar", action="store_true", help="Desactiva la cuenta (fin de las pruebas).")

    def handle(self, *args, **opciones):
        correo = opciones["correo"].strip().lower()
        existente = Usuario.objects.filter(correo=correo).select_related("perfil").first()
        if existente is not None and existente.perfil.codigo != SUPERUSUARIO:
            raise CommandError(f"{correo} ya es una cuenta real ({existente.perfil.nombre}); usa otro correo.")

        if opciones["desactivar"]:
            return self._desactivar(existente, correo)

        clave, generada = self._clave(opciones.get("clave"))
        perfil, _ = Perfil.objects.update_or_create(
            codigo=SUPERUSUARIO,
            defaults={"nombre": PERFIL_SUPERUSUARIO["nombre"], "permisos": PERFIL_SUPERUSUARIO["permisos"]},
        )
        if existente is None:
            usuario = Usuario.objects.create_superuser(
                correo, clave, nombre="Superusuario", apellido="Pruebas", perfil=perfil
            )
            accion = "creada"
        else:
            usuario = existente
            usuario.set_password(clave)
            accion = "restablecida"
        usuario.perfil = perfil
        usuario.is_active = True
        usuario.is_staff = True
        usuario.is_superuser = True
        usuario.dos_pasos_activo = False
        usuario.intentos_fallidos = 0
        usuario.bloqueado_hasta = None
        usuario.fecha_creacion = usuario.fecha_creacion or timezone.now()
        usuario.save()
        auditoria.registrar(None, auditoria.USUARIO_CREADO, "usuario", usuario.pk, {"perfil": SUPERUSUARIO, "via": "comando"})

        self.stdout.write(self.style.SUCCESS(f"Cuenta de pruebas {accion}."))
        self.stdout.write(f"  Correo:     {correo}")
        self.stdout.write(f"  Contraseña: {clave}" if generada else "  Contraseña: la que indicaste")
        self.stdout.write("  Acceso: panel de jefatura, terreno, tickets, equipos, auditoría, usuarios y /gestion-interna/")
        if not modo_pruebas():
            self.stdout.write(self.style.WARNING(
                "\nAhora está INERTE: define MODO_PRUEBAS=True en el servidor (en Vercel: Environment Variables) "
                "y vuelve a desplegar para poder entrar."
            ))
        self.stdout.write(self.style.WARNING(
            "Al terminar las pruebas: quita MODO_PRUEBAS o ejecuta `manage.py crear_superusuario --desactivar`."
        ))

    def _clave(self, indicada):
        clave = indicada or os.environ.get("SUPERUSUARIO_CLAVE", "")
        generada = False
        if not clave and sys.stdin.isatty():
            clave = getpass.getpass("Contraseña (Enter para generar una al azar): ")
            if clave and clave != getpass.getpass("Repite la contraseña: "):
                raise CommandError("Las contraseñas no coinciden.")
        if not clave:
            clave, generada = _clave_aleatoria(), True
        try:
            validate_password(clave)
        except ValidationError as exc:
            raise CommandError("Contraseña no válida: " + " ".join(exc.messages)) from None
        return clave, generada

    def _desactivar(self, usuario, correo):
        if usuario is None:
            raise CommandError(f"No existe la cuenta {correo}.")
        usuario.desactivar()
        self.stdout.write(self.style.SUCCESS(f"Cuenta {correo} desactivada y sesiones cerradas."))
