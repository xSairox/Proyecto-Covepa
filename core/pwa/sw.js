/* Service worker de COVEPA Mantenciones.
   Objetivo: que el técnico abra la app y registre una mantención sin señal (HU-05).
   - Pantallas de terreno: red primero (4 s) y, si falla, la última copia guardada. La app las guarda por adelantado
     (mensaje "paginas") para que abrir la app sin señal no dependa de haberlas visitado antes.
   - /static/: se sirve desde el caché y se actualiza en segundo plano.
   - Nunca guarda /api/, el login, la administración ni respuestas con redirección.
   - Solo en servidores de prueba (MODO_PRUEBAS): puede simular la falta de señal, para probar el modo sin conexión
     desde un computador. En producción ese código no se ejecuta nunca.
   __VERSION__ y __MODO_PRUEBAS__ se reemplazan al servir este archivo (core/views.py). */
'use strict';

const VERSION = '__VERSION__';
const CACHE_PAGINAS = `covepa-paginas-${VERSION}`;
const CACHE_ESTATICOS = `covepa-estaticos-${VERSION}`;
const ESPERA_RED_MS = 4000;

// Solo true en un servidor con MODO_PRUEBAS=True. Si el marcador no se reemplazó, queda apagado.
const MODO_PRUEBAS = '__MODO_PRUEBAS__' === 'true';
const CACHE_AJUSTES = `covepa-ajustes-${VERSION}`; // cada despliegue nuevo parte con la simulación apagada
const CLAVE_SIMULACION = '/__simular_sin_conexion__';
let simulado = MODO_PRUEBAS ? null : false; // null: aún no se lee el ajuste guardado

// Solo se guardan estas pantallas: lo que el técnico necesita en terreno
const PAGINAS_GUARDABLES = [
  /^\/$/,
  /^\/offline\/$/,
  /^\/mantenciones\/inicio\/$/,
  /^\/mantenciones\/registrar\/$/,
  /^\/mantenciones\/registro\/[0-9a-f-]{36}\/$/,
  /^\/tickets\/\d+\/$/,
];
const NUNCA = [/^\/api\//, /^\/gestion-interna\//, /^\/cuentas\//, /^\/auditoria\//, /^\/salud\//, /^\/cron\//];

// Último recurso si ni siquiera la pantalla "/offline/" está guardada: un aviso simple, nunca un error técnico
const PAGINA_SIN_CONEXION = '<!doctype html><html lang="es-CL"><head><meta charset="utf-8">'
  + '<meta name="viewport" content="width=device-width, initial-scale=1"><title>Función no disponible sin conexión</title></head>'
  + '<body style="font:16px/1.5 system-ui,sans-serif;max-width:420px;margin:15vh auto;padding:0 20px;color:#25241F">'
  + '<h1 style="font-size:1.4rem">Esta función no está disponible sin conexión</h1>'
  + '<p>Necesitas internet para abrir esta pantalla. Tus mantenciones registradas sin señal siguen guardadas en este dispositivo.</p>'
  + '<p><a href="/" style="color:#B8352F">Ir al inicio</a></p></body></html>';

const esGuardable = (ruta) => PAGINAS_GUARDABLES.some((r) => r.test(ruta)) && !NUNCA.some((r) => r.test(ruta));

async function respuestaCacheable(respuesta) {
  return respuesta && respuesta.ok && !respuesta.redirected && respuesta.type === 'basic';
}

async function guardarRecursos(urls) {
  const cache = await caches.open(CACHE_ESTATICOS);
  await Promise.all(urls.map(async (u) => {
    try {
      const r = await fetch(u, { credentials: 'same-origin' });
      if (await respuestaCacheable(r)) await cache.put(u, r);
    } catch (e) { /* sin red: se intentará en otra visita */ }
  }));
}

// Guarda pantallas completas (no solo sus archivos) para poder abrirlas sin señal aunque no se hayan visitado antes.
// Solo se guardan respuestas directas: una redirección (p. ej. "/") o un 403 no se guardan.
async function guardarPaginas(rutas) {
  const cache = await caches.open(CACHE_PAGINAS);
  await Promise.all(rutas.map(async (ruta) => {
    try {
      const r = await fetch(ruta, { credentials: 'same-origin' });
      if (!(await respuestaCacheable(r))) return;
      const copia = r.clone();
      await cache.put(ruta, r);
      // También los archivos de esa pantalla (JS, CSS): sin ellos, una pantalla nunca abierta con señal se vería pero no funcionaría
      const html = await copia.text();
      await guardarRecursos([...new Set([...html.matchAll(/(?:href|src)="(\/static\/[^"]+)"/g)].map((m) => m[1]))]);
    } catch (e) { /* sin red: se intentará en la próxima visita */ }
  }));
}

self.addEventListener('install', (evento) => {
  evento.waitUntil((async () => {
    const paginas = await caches.open(CACHE_PAGINAS);
    try {
      const r = await fetch('/offline/', { credentials: 'same-origin' });
      if (await respuestaCacheable(r)) {
        const copia = r.clone();
        await paginas.put('/offline/', r);
        // También sus archivos estáticos (CSS, íconos), para que se vea bien sin señal
        const html = await copia.text();
        const estaticos = [...new Set([...html.matchAll(/(?:href|src)="(\/static\/[^"]+)"/g)].map((m) => m[1]))];
        await guardarRecursos(estaticos);
      }
    } catch (e) { /* instalación sin red: la página sin conexión se guardará en la primera visita */ }
    await guardarRecursos(['/manifest.webmanifest']);
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (evento) => {
  evento.waitUntil((async () => {
    const vigentes = new Set([CACHE_PAGINAS, CACHE_ESTATICOS, CACHE_AJUSTES]);
    const nombres = await caches.keys();
    await Promise.all(nombres.filter((n) => n.startsWith('covepa-') && !vigentes.has(n)).map((n) => caches.delete(n)));
    await self.clients.claim();
  })());
});

function conTiempoLimite(promesa, ms) {
  return new Promise((resolver, rechazar) => {
    const t = setTimeout(() => rechazar(new Error('tiempo agotado')), ms);
    promesa.then((v) => { clearTimeout(t); resolver(v); }, (e) => { clearTimeout(t); rechazar(e); });
  });
}

async function navegacion(peticion, sinRed = false) {
  const url = new URL(peticion.url);
  const cache = await caches.open(CACHE_PAGINAS);
  try {
    if (sinRed) throw new Error('sin conexión simulada');
    const r = await conTiempoLimite(fetch(peticion), ESPERA_RED_MS);
    if (esGuardable(url.pathname) && (await respuestaCacheable(r))) await cache.put(url.pathname, r.clone());
    return r;
  } catch (e) {
    // Sin señal o red muy lenta: la última copia de esa pantalla, o la página de aviso
    // "/" es la dirección con la que se abre la app instalada y siempre redirige: nunca queda guardada tal cual,
    // así que sin señal se entrega la pantalla de inicio del técnico.
    const inicio = url.pathname === '/' ? await cache.match('/mantenciones/inicio/') : null;
    const copia = (await cache.match(url.pathname)) || inicio || (await cache.match('/offline/'));
    if (copia) return copia;
    return new Response(PAGINA_SIN_CONEXION, { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
  }
}

async function estatico(peticion, sinRed = false) {
  const cache = await caches.open(CACHE_ESTATICOS);
  const guardado = await cache.match(peticion);
  const red = sinRed ? Promise.resolve(null) : fetch(peticion).then(async (r) => {
    if (await respuestaCacheable(r)) await cache.put(peticion, r.clone());
    return r;
  }).catch(() => null);
  return guardado || (await red) || new Response('', { status: 504 });
}

// Cómo responde el service worker. Devuelve una promesa con la respuesta, o null si la petición sigue su camino normal a la red.
function resolver(peticion) {
  if (peticion.method !== 'GET') return null;
  const url = new URL(peticion.url);
  if (url.origin !== self.location.origin) return null; // Cloudinary y otros: directo a la red
  if (NUNCA.some((r) => r.test(url.pathname)) && !url.pathname.startsWith('/cuentas/')) return null;
  if (url.pathname === '/sw.js') return null;

  if (peticion.mode === 'navigate') {
    if (url.pathname.startsWith('/cuentas/') || NUNCA.some((r) => r.test(url.pathname))) return null; // el login siempre va a la red
    return navegacion(peticion);
  }
  if (url.pathname.startsWith('/static/') || url.pathname === '/manifest.webmanifest') return estatico(peticion);
  return null;
}

// Solo servidores de prueba. Con la simulación activa, toda petición falla como si no hubiera red, salvo lo que ya está
// guardado: las pantallas (o la página de aviso) y los archivos estáticos, igual que haría el service worker sin señal.
function resolverSinRed(peticion) {
  const url = new URL(peticion.url);
  if (url.origin === self.location.origin) {
    if (url.pathname === '/sw.js') return null;
    if (peticion.method === 'GET' && peticion.mode === 'navigate') return navegacion(peticion, true);
    if (peticion.method === 'GET' && (url.pathname.startsWith('/static/') || url.pathname === '/manifest.webmanifest')) {
      return estatico(peticion, true);
    }
  }
  return Promise.resolve(Response.error()); // la página lo ve como un fallo de red (fetch rechaza)
}

async function estaSimulado() {
  if (simulado === null) {
    try { simulado = !!(await (await caches.open(CACHE_AJUSTES)).match(CLAVE_SIMULACION)); } catch (e) { simulado = false; }
  }
  return simulado;
}

// Con la simulación activa el service worker tampoco usa la red por su cuenta (p. ej. para guardar pantallas por adelantado)
async function sinRedSimulada() {
  return MODO_PRUEBAS && (await estaSimulado());
}

async function fijarSimulado(activo) {
  const cache = await caches.open(CACHE_AJUSTES);
  if (activo) await cache.put(CLAVE_SIMULACION, new Response('1'));
  else await cache.delete(CLAVE_SIMULACION);
  simulado = activo;
}

self.addEventListener('fetch', (evento) => {
  const peticion = evento.request;
  if (MODO_PRUEBAS && simulado !== false) {
    // Servidor de pruebas con la simulación activa (o todavía sin leer el ajuste)
    evento.respondWith(estaSimulado().then((sinRed) => (sinRed ? resolverSinRed(peticion) : resolver(peticion)) || fetch(peticion)));
    return;
  }
  const respuesta = resolver(peticion);
  if (respuesta) evento.respondWith(respuesta);
});

self.addEventListener('message', (evento) => {
  const datos = evento.data || {};
  if (datos.tipo === 'cachear' && Array.isArray(datos.urls)) {
    const rutas = datos.urls.filter((u) => typeof u === 'string' && u.startsWith('/static/'));
    evento.waitUntil(sinRedSimulada().then((sinRed) => sinRed || guardarRecursos(rutas)));
  } else if (datos.tipo === 'paginas' && Array.isArray(datos.urls)) {
    const rutas = datos.urls.filter((u) => typeof u === 'string' && esGuardable(u));
    evento.waitUntil(sinRedSimulada().then((sinRed) => sinRed || guardarPaginas(rutas)));
  } else if (datos.tipo === 'limpiar') {
    // Cierre de sesión: se borran las pantallas guardadas (equipos compartidos). Los estáticos no tienen datos.
    evento.waitUntil(caches.delete(CACHE_PAGINAS));
  } else if (datos.tipo === 'simular' && MODO_PRUEBAS) {
    // La página espera la confirmación para cambiar su propio estado recién cuando el service worker ya respondería igual
    const puerto = evento.ports && evento.ports[0];
    evento.waitUntil(fijarSimulado(!!datos.activo).then(() => { if (puerto) puerto.postMessage({ activo: !!datos.activo }); }));
  }
});
