/* COVEPA Mantenciones · utilidades comunes, aviso de conexión y service worker.
   No hay JavaScript en línea en las plantillas (CSP): todo vive en archivos estáticos. */
(function () {
  'use strict';
  const cuerpo = document.body;
  const COVEPA = (window.COVEPA = window.COVEPA || {});

  COVEPA.cfg = {
    urlSesion: cuerpo.dataset.urlSesion,
    urlPaquete: cuerpo.dataset.urlPaquete,
    urlFirma: cuerpo.dataset.urlFirma,
    urlSincronizar: cuerpo.dataset.urlSincronizar,
    urlLogin: cuerpo.dataset.urlLogin,
    esTecnico: cuerpo.dataset.esTecnico === '1',
    usuarioId: cuerpo.dataset.usuarioId ? Number(cuerpo.dataset.usuarioId) : null,
    modoPruebas: cuerpo.dataset.modoPruebas === '1',
  };

  // ---------------------------------------------------------------- conexión
  // Todo el código pregunta por la conexión con COVEPA.enLinea(), nunca con navigator.onLine directamente.
  // En un servidor de pruebas (MODO_PRUEBAS) un interruptor permite simular que no hay señal desde un computador.
  // En producción (la página declara data-modo-pruebas="0") no existe el interruptor y se borra cualquier ajuste que haya quedado.
  // Una página que no declara nada simplemente no simula y deja el ajuste como está.
  const CLAVE_SIMULACION = 'covepa_sin_conexion_simulado';
  const guardado = () => { try { return localStorage.getItem(CLAVE_SIMULACION) === '1'; } catch (e) { return false; } };
  let simulado = COVEPA.cfg.modoPruebas && guardado();
  if (cuerpo.dataset.modoPruebas === '0') { try { localStorage.removeItem(CLAVE_SIMULACION); } catch (e) { /* sin almacenamiento */ } }
  COVEPA.enLinea = () => navigator.onLine && !simulado;
  COVEPA.simulandoSinConexion = () => simulado;
  if (COVEPA.cfg.modoPruebas && window.fetch) {
    // Con la simulación activa, cualquier petición de la página falla igual que sin red (incluidas las de Cloudinary)
    const fetchReal = window.fetch.bind(window);
    window.fetch = (...args) => (simulado ? Promise.reject(new TypeError('Failed to fetch')) : fetchReal(...args));
  }

  /** Crea elementos sin usar innerHTML: los datos siempre entran como texto (evita XSS). */
  COVEPA.el = function (etiqueta, atributos, ...hijos) {
    const nodo = document.createElement(etiqueta);
    Object.entries(atributos || {}).forEach(([clave, valor]) => {
      if (valor === null || valor === undefined || valor === false) return;
      if (clave === 'class') nodo.className = valor;
      else if (clave === 'texto') nodo.textContent = valor;
      else if (clave.startsWith('on') && typeof valor === 'function') nodo.addEventListener(clave.slice(2), valor);
      else nodo.setAttribute(clave, valor === true ? '' : valor);
    });
    hijos.flat().forEach((h) => {
      if (h === null || h === undefined || h === false) return;
      nodo.append(h.nodeType ? h : document.createTextNode(String(h)));
    });
    return nodo;
  };

  COVEPA.uuid = function () {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('');
    return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
  };

  COVEPA.fechaLegible = function (iso) {
    const f = new Date(iso);
    return f.toLocaleString('es-CL', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  };

  /** Sesión y token CSRF vigentes. Devuelve {autenticado, csrf} o {autenticado:false} si no hay red. */
  COVEPA.sesion = async function () {
    try {
      const r = await fetch(COVEPA.cfg.urlSesion, { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) return { autenticado: false, error: true };
      return await r.json();
    } catch (e) {
      return { autenticado: false, error: true };
    }
  };

  /**
   * Sube una foto o un video DIRECTO a Cloudinary con una firma del servidor.
   * Devuelve la evidencia lista para el JSON: {tipo, url, public_id, peso_kb, duracion_seg}.
   */
  COVEPA.subirACloudinary = async function (archivo, tipo) {
    const rf = await fetch(`${COVEPA.cfg.urlFirma}?tipo=${encodeURIComponent(tipo)}`, { credentials: 'same-origin', cache: 'no-store' });
    if (rf.status === 401) throw Object.assign(new Error('Sesión vencida'), { sesion: true });
    if (!rf.ok) throw new Error('No se pudo obtener la autorización de subida.');
    const f = await rf.json();
    const datos = new FormData();
    datos.append('file', archivo);
    datos.append('api_key', f.api_key);
    datos.append('timestamp', f.timestamp);
    datos.append('signature', f.firma);
    datos.append('folder', f.folder);
    datos.append('allowed_formats', f.allowed_formats);
    const ru = await fetch(f.url_subida, { method: 'POST', body: datos });
    if (!ru.ok) {
      let motivo = 'Cloudinary rechazó el archivo.';
      try { motivo = (await ru.json()).error.message || motivo; } catch (e) { /* sin detalle */ }
      throw new Error(motivo);
    }
    const r = await ru.json();
    return {
      tipo,
      url: r.secure_url,
      public_id: r.public_id,
      peso_kb: Math.max(1, Math.ceil((r.bytes || archivo.size) / 1024)),
      duracion_seg: typeof r.duration === 'number' ? r.duration : null,
    };
  };

  // ---------------------------------------------------------------- aviso de conexión
  const aviso = document.getElementById('estado-conexion');
  function actualizarConexion() {
    if (aviso) aviso.classList.toggle('visible', !COVEPA.enLinea());
    document.dispatchEvent(new CustomEvent('covepa:conexion', { detail: { enLinea: COVEPA.enLinea() } }));
  }
  window.addEventListener('online', actualizarConexion);
  window.addEventListener('offline', () => { actualizarConexion(); leerPaginasGuardadas(); });
  actualizarConexion();
  if (!COVEPA.enLinea()) leerPaginasGuardadas(); // la app se abrió sin señal

  // ---------------------------------------------------------------- interruptor «Simular sin conexión» (solo servidores de prueba)
  const interruptor = COVEPA.cfg.modoPruebas ? document.querySelector('[data-simular-sin-conexion]') : null;

  function pintarInterruptor() {
    if (!interruptor) return;
    interruptor.setAttribute('aria-checked', simulado ? 'true' : 'false');
    const texto = interruptor.querySelector('[data-interruptor-texto]');
    if (texto) texto.textContent = simulado ? 'Simulando sin conexión' : 'Simular sin conexión';
  }

  /** Le pide al service worker que simule (o deje de simular) la falta de red y espera su confirmación. */
  function simularEnServiceWorker(activo) {
    return new Promise((resolver) => {
      const sw = navigator.serviceWorker && navigator.serviceWorker.controller;
      if (!sw) { resolver(false); return; }
      const canal = new MessageChannel();
      const limite = setTimeout(() => resolver(false), 2000);
      canal.port1.onmessage = () => { clearTimeout(limite); resolver(true); };
      sw.postMessage({ tipo: 'simular', activo }, [canal.port2]);
    });
  }

  /** Aplica el estado en la página y avisa a la app, igual que cuando el navegador pierde o recupera la señal. */
  function aplicarSimulacion(activo) {
    simulado = activo;
    pintarInterruptor();
    actualizarConexion();
    if (activo) window.dispatchEvent(new Event('offline'));
    else if (navigator.onLine) window.dispatchEvent(new Event('online')); // dispara el envío automático de lo pendiente
  }

  async function alternarSimulacion() {
    const activo = !simulado;
    interruptor.disabled = true;
    // Primero el service worker: así, cuando la app se entera, las peticiones ya responden como corresponde
    await simularEnServiceWorker(activo);
    try { if (activo) localStorage.setItem(CLAVE_SIMULACION, '1'); else localStorage.removeItem(CLAVE_SIMULACION); } catch (e) { /* sin almacenamiento */ }
    aplicarSimulacion(activo);
    interruptor.disabled = false;
  }

  if (interruptor) {
    pintarInterruptor();
    interruptor.addEventListener('click', alternarSimulacion);
    // Otra pestaña cambió el interruptor: esta pestaña lo sigue
    window.addEventListener('storage', (ev) => { if (ev.key === CLAVE_SIMULACION) aplicarSimulacion(ev.newValue === '1'); });
    if (navigator.serviceWorker) navigator.serviceWorker.addEventListener('controllerchange', () => simularEnServiceWorker(simulado));
  }

  // ---------------------------------------------------------------- sin conexión: avisar en vez de abrir una pantalla de error
  let avisoFlotante = null;
  let temporizadorAviso = null;
  /** Mensaje breve que se oculta solo; no mueve el contenido ni saca a la persona de la pantalla actual. */
  COVEPA.avisar = function (texto) {
    if (!avisoFlotante) {
      avisoFlotante = COVEPA.el('div', { class: 'aviso-flotante', role: 'status', 'aria-live': 'polite' });
      document.body.append(avisoFlotante);
    }
    avisoFlotante.replaceChildren(texto);
    // Un cuadro de la animación antes de mostrarlo, para que la transición se vea
    requestAnimationFrame(() => avisoFlotante.classList.add('visible'));
    clearTimeout(temporizadorAviso);
    temporizadorAviso = setTimeout(() => avisoFlotante.classList.remove('visible'), 4500);
  };

  // Pantallas que el dispositivo tiene guardadas. Solo se bloquea un enlace cuando esta lista se pudo leer:
  // si no, se deja navegar y el service worker muestra la pantalla de "no disponible sin conexión".
  const paginasGuardadas = new Set();
  let listaLeida = false;
  async function leerPaginasGuardadas() {
    if (!('caches' in window)) return;
    try {
      const rutas = new Set();
      for (const nombre of await caches.keys()) {
        if (!nombre.startsWith('covepa-paginas-')) continue;
        (await (await caches.open(nombre)).keys()).forEach((p) => rutas.add(new URL(p.url).pathname));
      }
      paginasGuardadas.clear();
      rutas.forEach((r) => paginasGuardadas.add(r));
      listaLeida = true;
    } catch (e) { listaLeida = false; }
  }
  const disponibleSinConexion = (ruta) => ruta.startsWith('/static/') || ruta === '/offline/'
    || paginasGuardadas.has(ruta) || (ruta === '/' && paginasGuardadas.has('/mantenciones/inicio/'));

  document.addEventListener('click', (ev) => {
    if (COVEPA.enLinea() || !listaLeida || ev.defaultPrevented || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
    const enlace = ev.target.closest ? ev.target.closest('a[href]') : null;
    if (!enlace || enlace.target === '_blank' || enlace.hasAttribute('download')) return;
    const destino = new URL(enlace.href, location.href);
    if (destino.origin !== location.origin || (destino.pathname === location.pathname && destino.search === location.search)) return;
    if (disponibleSinConexion(destino.pathname)) return;
    ev.preventDefault();
    COVEPA.avisar('Esta función no está disponible sin conexión.');
  });

  document.addEventListener('click', (ev) => {
    if (!ev.target.closest) return;
    if (ev.target.closest('[data-reintentar]')) location.reload();
    else if (ev.target.closest('[data-volver]')) {
      if (history.length > 1) history.back(); else location.assign('/');
    }
  });

  // ---------------------------------------------------------------- service worker
  function avisarServiceWorker(mensaje) {
    if (navigator.serviceWorker && navigator.serviceWorker.controller) navigator.serviceWorker.controller.postMessage(mensaje);
  }

  // Pantallas que el técnico necesita sin señal. Se piden desde su inicio (con señal) y tras cada actualización de la app,
  // porque al actualizarse el service worker borra los cachés anteriores.
  const PANTALLAS_DE_TERRENO = ['/mantenciones/inicio/', '/mantenciones/registrar/'];
  function guardarPantallasDeTerreno() {
    const sw = navigator.serviceWorker && navigator.serviceWorker.controller;
    if (!sw || !COVEPA.enLinea() || document.body.dataset.esTecnico !== '1') return;
    if (location.pathname === '/mantenciones/inicio/') sw.postMessage({ tipo: 'paginas', urls: PANTALLAS_DE_TERRENO });
  }

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.addEventListener('controllerchange', guardarPantallasDeTerreno);
    window.addEventListener('load', async () => {
      try {
        const registro = await navigator.serviceWorker.register('/sw.js', { scope: '/' });
        await navigator.serviceWorker.ready;
        // Guarda lo que esta página ya cargó (en la primera visita el SW aún no la controlaba)
        const recursos = performance.getEntriesByType('resource').map((r) => new URL(r.name).pathname).filter((p) => p.startsWith('/static/'));
        const mensaje = { tipo: 'cachear', urls: [...new Set(recursos)] };
        (registro.active || navigator.serviceWorker.controller).postMessage(mensaje);
        if (interruptor) await simularEnServiceWorker(simulado); // el service worker adopta el estado que tiene la página
        guardarPantallasDeTerreno();
        setTimeout(leerPaginasGuardadas, 1500); // tras guardar las pantallas de terreno
      } catch (e) {
        console.warn('No se pudo registrar el service worker', e);
      }
    });
  }

  // Sin conexión, un formulario que se envía al servidor no puede completarse: se avisa en vez de mostrar el error del navegador.
  // Los formularios que la app maneja por su cuenta (p. ej. registrar una mantención) ya llamaron a preventDefault.
  document.addEventListener('submit', (ev) => {
    const form = ev.target;
    if (!form || ev.defaultPrevented || COVEPA.enLinea() || form.hasAttribute('data-sin-conexion')) return;
    if ((form.method || 'get').toLowerCase() === 'get') {
      if (!listaLeida || disponibleSinConexion(new URL(form.action || location.href, location.href).pathname)) return;
      ev.preventDefault();
      COVEPA.avisar('Esta función no está disponible sin conexión.');
    } else {
      ev.preventDefault();
      COVEPA.avisar('Esta acción necesita conexión. Inténtalo cuando vuelva la señal.');
    }
  });

  // Al cerrar sesión se borran las páginas guardadas (equipos compartidos). La cola de envío NO se borra.
  document.addEventListener('submit', (ev) => {
    const form = ev.target;
    if (ev.defaultPrevented) return;
    if (form && form.action && form.action.endsWith('/cuentas/logout/')) avisarServiceWorker({ tipo: 'limpiar' });
  });

  // Envío único: un formulario con data-envio-unico no se manda dos veces si la persona toca el botón otra vez mientras carga.
  // El servidor también lo rechaza (tickets/services.py), pero así se ve al instante que el envío está en curso.
  // Va al final para correr después de los otros "submit": si otro script frenó el envío (validación, sin conexión), no se bloquea nada.
  const ESPERA_MAXIMA_MS = 30000; // Vercel corta las funciones a los 30 s (vercel.json); pasado ese tiempo se permite reintentar
  const botonesDeEnvio = (form) => form.querySelectorAll('button[type="submit"], button:not([type])');

  function liberarEnvio(form) {
    delete form.dataset.enviando;
    botonesDeEnvio(form).forEach((b) => {
      if (b.dataset.textoOriginal !== undefined) { b.textContent = b.dataset.textoOriginal; delete b.dataset.textoOriginal; }
      b.disabled = false;
    });
  }

  document.addEventListener('submit', (ev) => {
    const form = ev.target;
    if (!form || !form.hasAttribute || !form.hasAttribute('data-envio-unico')) return;
    if (form.dataset.enviando) { ev.preventDefault(); return; } // segundo envío mientras el primero está en curso
    if (ev.defaultPrevented) return;
    form.dataset.enviando = '1';
    botonesDeEnvio(form).forEach((b) => { b.dataset.textoOriginal = b.textContent; b.textContent = 'Guardando…'; b.disabled = true; });
    setTimeout(() => liberarEnvio(form), ESPERA_MAXIMA_MS);
  });

  // Al volver con «atrás», el navegador puede devolver la página tal como quedó, con el botón bloqueado.
  window.addEventListener('pageshow', (ev) => {
    if (ev.persisted) document.querySelectorAll('form[data-envio-unico]').forEach(liberarEnvio);
  });
})();
