"""resolver_pagina: de la frase de inscripción del usuario a la URL de la página donde apuntarse."""
from .clientes import FaltaClave
from .esquemas import Eleccion, Entidad, Plazo
from .resolver import decidir, resolver_pagina

__all__ = ["resolver_pagina", "decidir", "Entidad", "Eleccion", "Plazo", "FaltaClave"]
