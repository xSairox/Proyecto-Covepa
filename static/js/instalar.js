/* COVEPA Mantenciones · instalar la app en el celular (PWA).
   Android, Chrome y Edge avisan con "beforeinstallprompt": el botón "Instalar la app" abre el cuadro del navegador.
   iPhone y iPad (Safari) no tienen ese aviso: se muestran los pasos para "Añadir a pantalla de inicio".
   Si la app ya está instalada y abierta como app, el bloque no aparece.

   Dos usos del mismo script:
   - Perfil (#instalar sin data-siempre): el bloque aparece solo cuando se puede instalar.
   - Inicio de sesión (#instalar con data-siempre): en celulares el botón se ve siempre. Si el navegador no ofrece
     el cuadro de instalación (iPhone, o Android antes de que el navegador lo habilite), el botón muestra los pasos manuales. */
(function () {
  'use strict';
  const bloque = document.getElementById('instalar');
  if (!bloque) return;
  const boton = document.getElementById('instalar-boton');
  const ayudaIos = document.getElementById('instalar-ios');
  const ayudaOtro = document.getElementById('instalar-otro'); // pasos para Android y otros navegadores (solo en el inicio de sesión)
  const siempre = bloque.hasAttribute('data-siempre');

  const comoApp = () => window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;
  const esIos = () => /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const esAndroid = () => /android/i.test(navigator.userAgent);
  if (comoApp()) return;

  let aviso = null;

  // Sin cuadro del navegador, el botón muestra u oculta los pasos manuales que corresponden al aparato.
  function alternarPasos() {
    const pasos = esIos() ? ayudaIos : ayudaOtro;
    if (!pasos) return;
    pasos.hidden = !pasos.hidden;
    boton.setAttribute('aria-expanded', String(!pasos.hidden));
  }

  window.addEventListener('beforeinstallprompt', (evento) => {
    evento.preventDefault();       // el botón decide cuándo mostrar el cuadro del navegador
    aviso = evento;
    bloque.hidden = false;
    boton.hidden = false;
    boton.removeAttribute('aria-expanded');
    ayudaIos.hidden = true;
    if (ayudaOtro) ayudaOtro.hidden = true;
  });

  boton.addEventListener('click', async () => {
    if (!aviso) {                  // no hay cuadro del navegador: solo el inicio de sesión llega aquí, con el botón siempre visible
      if (siempre) alternarPasos();
      return;
    }
    const guardado = aviso;
    aviso = null;                  // el aviso solo puede usarse una vez
    guardado.prompt();
    const eleccion = await guardado.userChoice;
    if (!siempre || eleccion.outcome === 'accepted') boton.hidden = true;
    if (siempre && eleccion.outcome === 'accepted') bloque.hidden = true;
  });

  window.addEventListener('appinstalled', () => { bloque.hidden = true; });

  if (siempre) {
    // Celulares: el botón está desde el primer momento. En computador solo aparece si el navegador permite instalar.
    if (esIos() || esAndroid()) {
      bloque.hidden = false;
      boton.hidden = false;
    }
  } else if (esIos()) {
    bloque.hidden = false;
    ayudaIos.hidden = false;
  }
})();
