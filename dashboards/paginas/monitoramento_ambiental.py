import painel_alertas
from contexto import ALERTAS_GOLD_DIR, TI_PATH, estudos_piloto, nomes_piloto
from design_system.components import cabecalho_pagina

cabecalho_pagina("Monitoramento ambiental",
                 piloto=nomes_piloto(estudos_piloto(), "Monitoramento ambiental"),
                 descricao="Alertas de desmatamento no interior da terra indígena e no entorno.")
painel_alertas.render(ALERTAS_GOLD_DIR, TI_PATH)
