from unittest.mock import Mock

import numpy as np

from orquestador.categorias import InterpretadorCategorias, REFERENCIAS


def test_solo_elige_una_categoria_si_supera_a_las_alternativas():
    vectores = np.repeat(np.eye(len(REFERENCIAS)), [len(frases) for frases in REFERENCIAS.values()], axis=0)
    codificar = Mock(side_effect=[
        vectores,
        np.array([[.91, .86, .79, .84, .82]]),
        np.array([[.91, .907, .79, .84, .82]]),
        np.array([[.87, .84, .79, .83, .81]]),
        np.array([[.91, .86, .79, .92, .82]]),
    ])
    interpretar = InterpretadorCategorias(codificar).interpretar
    assert interpretar("Una propuesta artística") == "cultura"
    assert interpretar("Todavía no sé cuál") is None
    assert interpretar("Me da lo mismo") is None
    assert interpretar("Un recital en concreto") is None
    assert codificar.call_count == 5
