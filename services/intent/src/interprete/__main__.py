"""Prueba rápida (necesita las claves del .env), desde la raíz del repo:

    PYTHONPATH=services/intent/src uv run python -m interprete "quiero apuntarme al maraton de valencia"
"""
import json
import sys

from . import interpretar

if len(sys.argv) < 2:
    sys.exit('uso: PYTHONPATH=services/intent/src python -m interprete "frase del usuario" [ciudad_por_defecto]')
print(json.dumps(interpretar(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None), ensure_ascii=False, indent=2))
