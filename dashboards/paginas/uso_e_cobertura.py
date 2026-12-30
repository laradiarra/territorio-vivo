import painel_cobertura
from contexto import COBERTURA_GOLD_DIR, TI_PATH, estudos_piloto, nomes_piloto
from design_system.components import cabecalho_pagina

cabecalho_pagina("Uso e cobertura da terra",
                 piloto=nomes_piloto(estudos_piloto(), "Uso e cobertura da terra"))
painel_cobertura.render(COBERTURA_GOLD_DIR, TI_PATH)
