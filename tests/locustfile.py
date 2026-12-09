"""CP03 · Prueba de carga con Locust (informe, sección 9).

Simula técnicos que descargan su paquete de datos y sincronizan formularios.
Uso (contra un entorno de pruebas, nunca contra datos reales):

    pip install locust
    export COVEPA_CORREO=tecnico@covepa.test COVEPA_CLAVE=...
    export COVEPA_EQUIPO=GEN-FRE-01 COVEPA_PLANTILLA_ID=1
    locust -f tests/locustfile.py --host https://TU-PROYECTO.vercel.app --users 20 --spawn-rate 2 --run-time 3m --headless

Hay tres formas de medir la sincronización:
  1. Sin más variables: los formularios del generador llevan una foto inexistente, así que el servidor responde 400 a propósito.
     Mide la ruta de validación (sesión, CSRF, plantilla en Mongo), pero no la escritura en las bases.
  2. Para medir también la escritura SIN tocar Cloudinary, usa un equipo cuya foto no es obligatoria:
         export COVEPA_EQUIPO=UPS-FRE-01 COVEPA_PLANTILLA_ID=2
     Cada envío crea un registro en PostgreSQL y un documento en MongoDB (ideal para CP03 y CP24).
  3. Con un generador y una foto real: define COVEPA_PUBLIC_ID con el public_id de una foto ya subida a la carpeta autorizada.
     Ojo: cada envío consulta la API de administración de Cloudinary, que tiene un límite de consultas por hora.
(Cada envío usa un UUID nuevo, así que cada uno crea un registro.)

Si el despliegue tiene la Protección de Vercel activada, Locust no pasa del muro de ingreso de Vercel. En Vercel, en Settings >
Deployment Protection, genera el «Protection Bypass for Automation» y defínelo solo en tu terminal (no lo pegues en chats ni
lo subas al repositorio): export COVEPA_VERCEL_BYPASS=... Anula el secreto cuando termines las pruebas."""

import json
import os
import uuid
from datetime import datetime, timedelta, timezone

from locust import HttpUser, between, task

CORREO = os.environ.get("COVEPA_CORREO", "tecnico@covepa.test")
CLAVE = os.environ.get("COVEPA_CLAVE", "")
EQUIPO = os.environ.get("COVEPA_EQUIPO", "GEN-FRE-01")
PLANTILLA_ID = int(os.environ.get("COVEPA_PLANTILLA_ID", "1"))
PUBLIC_ID = os.environ.get("COVEPA_PUBLIC_ID", "")
BYPASS = os.environ.get("COVEPA_VERCEL_BYPASS", "")
ES_UPS = EQUIPO.upper().startswith("UPS")
ESCRIBE = ES_UPS or bool(PUBLIC_ID)  # en estos casos se espera 201: un 400 es un error de configuración


class Tecnico(HttpUser):
    wait_time = between(2, 6)

    def on_start(self):
        if BYPASS:
            self.client.headers["x-vercel-protection-bypass"] = BYPASS
        r = self.client.get("/cuentas/login/", name="login (GET)")
        token = r.cookies.get("csrftoken", "")
        r = self.client.post(
            "/cuentas/login/",
            {"correo": CORREO, "password": CLAVE, "csrfmiddlewaretoken": token},
            headers={"Referer": self.host + "/cuentas/login/"},
            name="login (POST)",
            allow_redirects=False,
        )
        if r.status_code != 302:
            raise RuntimeError("No se pudo iniciar sesión: revisa COVEPA_CORREO y COVEPA_CLAVE.")
        self.usuario_id = self.client.get("/api/v1/sesion/", name="api sesión").json()["usuario"]["id"]

    @task(3)
    def paquete(self):
        self.client.get("/api/v1/paquete/", name="api paquete")

    @task(1)
    def inicio(self):
        self.client.get("/mantenciones/inicio/", name="pantalla inicio")

    @task(2)
    def sincronizar(self):
        sesion = self.client.get("/api/v1/sesion/", name="api sesión").json()
        ahora = datetime.now(timezone.utc)
        evidencias = []
        if ES_UPS:
            # La foto de la UPS es opcional: el envío se guarda de verdad sin pasar por Cloudinary
            categoria = "UPS"
            plantilla = {"id": PLANTILLA_ID, "nombre": "UPS · revisión mensual", "version": 1}
            respuestas = {"carga_bateria": 80, "alarmas_activas": False}
        else:
            categoria = "Generador"
            plantilla = {"id": PLANTILLA_ID, "nombre": "Generador · prueba semanal", "version": 1}
            respuestas = {"horometro_inicial": 1000, "horometro_final": 1001.5, "nivel_aceite_ok": True, "nivel_combustible": "Lleno"}
            if PUBLIC_ID:
                evidencias = [{"campo": "foto_equipo", "tipo": "foto", "url": "", "public_id": PUBLIC_ID, "peso_kb": 100}]
        doc = {
            "_id": str(uuid.uuid4()),
            "equipo": {"codigo": EQUIPO, "categoria": categoria},
            "sucursal": "Fresia",
            "plantilla": plantilla,
            "tecnico_id": self.usuario_id,
            "inicio": (ahora - timedelta(minutes=15)).isoformat(),
            "termino": ahora.isoformat(),
            "respuestas": respuestas,
            "evidencias": evidencias,
            "origen": "app_movil",
        }
        with self.client.post(
            "/api/v1/mantenciones/sincronizar/",
            data=json.dumps(doc),
            headers={"Content-Type": "application/json", "X-CSRFToken": sesion["csrf"], "Referer": self.host + "/"},
            name="api sincronizar",
            catch_response=True,
        ) as r:
            # 201 = guardado; 400 = rechazo de validación esperado solo cuando el generador va sin foto real
            if r.status_code == 201 or (r.status_code == 400 and not ESCRIBE):
                r.success()
            else:
                r.failure(f"código inesperado {r.status_code}")
