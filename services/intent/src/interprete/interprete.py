"""Une el clasificador de intenciones con resolver_pagina: de la frase del STT a la acción a tomar."""
from functools import cache
from typing import Callable, Protocol

from clasificador_intenciones import ClasificadorIntenciones, Prediccion
from resolver_pagina import resolver_pagina


class _Clasificador(Protocol):
    def clasificar(self, texto: str) -> Prediccion: ...


@cache
def clasificador_por_defecto() -> ClasificadorIntenciones:
    """Entrenado una vez por proceso con los ejemplos incluidos (< 1 s)."""
    return ClasificadorIntenciones().entrenar()


def interpretar(texto: str, ciudad_por_defecto: str | None = None, *,
                clasificador: _Clasificador | None = None,
                resolver: Callable[..., dict] = resolver_pagina) -> dict:
    """Clasifica la frase y, solo si es `signup`, busca la página de inscripción.

    Devuelve siempre `intencion` y `confianza` (del clasificador):
      - signup:    + `pagina`, el dict de resolver_pagina (con su propia `accion` y su `confianza`)
      - recommend: sin más datos (la recomendación de eventos aún no está implementada)
      - otro:      sin más datos (también cuando la confianza queda bajo el umbral)

    Los errores de resolver_pagina (claves que faltan, red, API) se propagan: decide el llamador.
    """
    intencion, confianza = (clasificador or clasificador_por_defecto()).clasificar(texto)
    r = {"intencion": intencion, "confianza": confianza}
    if intencion == "signup":
        r["pagina"] = resolver(texto, ciudad_por_defecto=ciudad_por_defecto)
    return r
