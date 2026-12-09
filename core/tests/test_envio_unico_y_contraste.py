"""Comprobaciones estáticas (sin Django) de dos correcciones de la validación con el cliente:
el envío único de los formularios de tickets (doble clic) y el contraste del tema oscuro (D-13)."""
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _leer(ruta: str) -> str:
    return (RAIZ / ruta).read_text(encoding="utf-8")


class EnvioUnico(unittest.TestCase):
    def test_todos_los_formularios_post_de_tickets_llevan_la_marca(self):
        for plantilla in ("templates/tickets/detalle.html", "templates/tickets/form.html"):
            formularios = re.findall(r"<form\b[^>]*>", _leer(plantilla))
            posts = [f for f in formularios if 'method="post"' in f]
            self.assertTrue(posts, plantilla)
            for f in posts:
                self.assertIn("data-envio-unico", f, f"{plantilla}: {f}")

    def test_el_script_cancela_el_segundo_envio_y_libera_al_volver(self):
        js = _leer("static/js/app.js")
        self.assertIn("data-envio-unico", js)
        self.assertIn("pageshow", js)
        self.assertRegex(js, r"dataset\.enviando\)\s*\{\s*ev\.preventDefault\(\)")


def _luminancia(color: str) -> float:
    canales = [int(color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lineal = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * lineal[0] + 0.7152 * lineal[1] + 0.0722 * lineal[2]


def _contraste(a: str, b: str) -> float:
    mayor, menor = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (mayor + 0.05) / (menor + 0.05)


def _tokens_oscuros() -> dict:
    """Variables del bloque :root[data-tema="oscuro"] de covepa.css."""
    css = _leer("static/css/covepa.css")
    bloque = re.search(r':root\[data-tema="oscuro"\]\s*\{(.*?)\n\}', css, re.S).group(1)
    return dict(re.findall(r"--([a-z-]+):\s*(#[0-9A-Fa-f]{6})", bloque))


class ContrasteDelTemaOscuro(unittest.TestCase):
    """WCAG 2.1 AA: 4.5:1 para texto normal. Lighthouse (CP25) marcó enlaces (3.84) y texto del botón (4.27)."""

    FONDOS = ("papel", "superficie", "neutro-fondo", "amarillo-suave", "alerta-fondo", "vencido-fondo",
              "curso-fondo", "ok-fondo", "borde")

    def test_los_enlaces_se_leen_sobre_todos_los_fondos(self):
        t = _tokens_oscuros()
        for token in ("enlace", "enlace-hover"):
            for fondo in self.FONDOS:
                self.assertGreaterEqual(_contraste(t[token], t[fondo]), 4.5, f"{token} sobre {fondo}")

    def test_el_texto_blanco_se_lee_sobre_los_botones_rojos(self):
        t = _tokens_oscuros()
        for token in ("rojo", "boton-hover"):
            self.assertGreaterEqual(_contraste("#FFFFFF", t[token]), 4.5, f"blanco sobre {token}")

    def test_los_tokens_del_tema_claro_no_cambian(self):
        css = _leer("static/css/covepa.css")
        self.assertIn("--enlace: var(--rojo);", css)
        self.assertIn("--boton-hover: var(--rojo-hover);", css)

    def test_el_tema_del_sistema_usa_los_mismos_colores_que_el_elegido(self):
        css = _leer("static/css/covepa.css")
        for token, valor in _tokens_oscuros().items():
            if token in ("enlace", "enlace-hover", "boton-hover"):
                self.assertIn(f"--{token}: {valor}", css.split("@media (prefers-color-scheme: dark)")[1], token)


def _mezclar(texto: str, fondo: str, opacidad: float) -> str:
    """Color de un borde del color del texto con la opacidad dada, ya compuesto sobre el fondo."""
    t = [int(texto.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    f = [int(fondo.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02X%02X%02X" % tuple(round(opacidad * a + (1 - opacidad) * b) for a, b in zip(t, f))


def _tokens_claros() -> dict:
    css = _leer("static/css/covepa.css")
    bloque = re.search(r"^:root \{(.*?)\n\}", css, re.S | re.M).group(1)
    return dict(re.findall(r"--([a-z-]+):\s*(#[0-9A-Fa-f]{6})", bloque))


class EtiquetasDeEstado(unittest.TestCase):
    """Los chips y la etiqueta del código llevan borde (el relleno solo no se distingue de la tarjeta) y son más grandes."""

    TONOS = (("neutro", "neutro-fondo"), ("ok", "ok-fondo"), ("alerta", "alerta-fondo"),
             ("vencido", "vencido-fondo"), ("curso", "curso-fondo"))

    def _regla(self, selector: str) -> str:
        css = _leer("static/css/covepa.css")
        return re.search(re.escape(selector) + r"\s*\{(.*?)\}", css, re.S).group(1)

    def test_el_borde_se_ve_sobre_la_tarjeta_y_el_fondo_en_los_dos_temas(self):
        css = _leer("static/css/covepa.css")
        opacidad = int(re.search(r"color-mix\(in srgb, currentColor (\d+)%", self._regla(".chip")).group(1)) / 100
        for nombre, t in (("claro", _tokens_claros()), ("oscuro", _tokens_oscuros())):
            for texto, _fondo in self.TONOS:
                for superficie in ("superficie", "papel"):
                    borde = _mezclar(t[texto], t[superficie], opacidad)
                    self.assertGreaterEqual(_contraste(borde, t[superficie]), 3.0, f"{nombre}: borde de {texto} sobre {superficie}")
        self.assertIn("color-mix(in srgb, currentColor", css)

    def test_el_texto_de_los_chips_se_lee_sobre_su_relleno_en_los_dos_temas(self):
        for nombre, t in (("claro", _tokens_claros()), ("oscuro", _tokens_oscuros())):
            for texto, fondo in self.TONOS:
                self.assertGreaterEqual(_contraste(t[texto], t[fondo]), 4.5, f"{nombre}: {texto} sobre {fondo}")

    def test_los_chips_y_el_codigo_son_mas_grandes_y_tienen_respaldo_de_borde(self):
        for selector, minimo in ((".chip", 0.85), (".item__titulo .codigo", 0.85)):
            regla = self._regla(selector)
            tamano = float(re.search(r"font-size:\s*([\d.]+)rem", regla).group(1))
            self.assertGreaterEqual(tamano, minimo, selector)
            self.assertIn("border: 1px solid currentColor;", regla, f"{selector}: falta el borde de respaldo")

    def test_el_codigo_de_equipo_suelto_se_lee_mejor_que_el_texto_secundario(self):
        self.assertRegex(_leer("static/css/covepa.css"), r"\.item__meta\.codigo\s*\{[^}]*color:\s*var\(--neutro\)")
        for nombre, t in (("claro", _tokens_claros()), ("oscuro", _tokens_oscuros())):
            nuevo = _contraste(t["neutro"], t["superficie"])
            self.assertGreater(nuevo, _contraste(t["tinta-suave"], t["superficie"]), nombre)
            self.assertGreaterEqual(nuevo, 7.0, nombre)


if __name__ == "__main__":
    unittest.main()
