# -*- coding: utf-8 -*-
"""
Dicionário de tabelas para o PDF de documentação da ATI.

Descreve, coluna a coluna, as tabelas de `ati_orc` e `ati_acomp` — a função de cada campo e o que
mudou nele no ciclo 2025-2027. É o conteúdo dos blocos 5 e 6 do `gerar_pdf_ati`.

A ORDEM das tabelas dentro de cada app é a ordem de importância da MUDANÇA, não alfabética: quem
mudou mais aparece primeiro, porque é o que a ATI precisa reler com atenção. Quem não mudou fica
no fim, resumido.

Formato de cada coluna: (nome, status, descrição)
  status ∈ {novo, removido, alterado, "", "chave"}  -> vira a tarja colorida no PDF
  "" = sem mudança em relação ao banco antigo
"""

# =============================================================================================
# ati_orc — o que foi PLANEJADO. Preenchido pela ATI, a partir do plano de trabalho dela.
# =============================================================================================

ATI_ORC = [
    # -------------------------------------------------------------- 1. meta (tabela nova)
    dict(
        tabela="meta",
        titulo="A tabela mais importante do ciclo",
        mudanca="TABELA NOVA",
        peso="alta",
        resumo="Não existia no banco antigo. É a meta do plano de trabalho, numerada exatamente "
               "como a sua ATI numera no próprio plano.",
        unico="(plano, codigo_local)",
        colunas=[
            ("id", "", "Chave primária. Use a sua faixa de IDs reservada."),
            ("plano_id", "novo", "A que plano de trabalho a meta pertence. Obrigatório."),
            ("codigo_local", "novo",
             "O código da meta COMO ESTÁ NO SEU PLANO — '4', 'MA07', 'PI-2'. Aceita texto, não só "
             "número. É por aqui que a CAMF confere a sua prestação de contas contra o documento."),
            ("descricao", "novo", "O enunciado da meta, como no plano de trabalho."),
            ("observacao", "novo", "Livre. Bom lugar para registrar de qual versão do plano veio."),
        ],
        atencao=("A numeração é LOCAL ao seu plano. A meta 1 da sua ATI não é a meta 1 de outra — "
                 "a CAMF não compara metas entre ATIs pelo número. Não tente 'traduzir' a sua "
                 "numeração para nenhum padrão: mande exatamente o que está no seu plano."),
    ),

    # -------------------------------------------------------------- 2. atividade (mais mexida)
    dict(
        tabela="atividade",
        titulo="A tabela central — e a que mais mudou",
        mudanca="3 COLUNAS REMOVIDAS · 2 NOVAS · 1 REGRA ALTERADA",
        peso="alta",
        resumo="Tudo pendura aqui: orçamento, timesheet, lançamento e espaço participativo. "
               "Perdeu três colunas de classificação e ganhou o vínculo com a meta.",
        unico="(plano, descricao)",
        colunas=[
            ("id", "", "Chave primária. Use a sua faixa de IDs."),
            ("plano_id", "", "A que plano pertence. Obrigatório."),
            ("meta_id", "novo",
             "A meta que esta atividade ajuda a cumprir. OBRIGATÓRIO — sem meta a atividade não "
             "entra no banco. Uma atividade pertence a UMA meta só (ver bloco 3)."),
            ("regiao_id", "novo",
             "A região (R1–R5) da atividade, direto aqui. Opcional. Evita ter de deduzir a região "
             "pela cadeia plano → instituição → vigência."),
            ("codigo", "", "O código que a sua ATI usa: 'MA04', 'MR01', 'MF00'. Opcional no banco, "
             "mas mande sempre — é como a CAMF liga a atividade ao seu plano."),
            ("dt_inicio / dt_fim", "", "Período previsto de execução da atividade."),
            ("descricao", "",
             "O nome e descrição da atividade. Deixou de ser único no banco inteiro e passou a "
             "ser único DENTRO DO PLANO."),
            ("descricao_metodologica", "", "Como a atividade é executada. Texto livre, opcional."),
            ("situacao_atividade_id", "", "Planejada / Em execução / Concluída — catálogo da CAMF."),
            ("classificacao_atividade_id", "", "Fim / Apoio / Gestão — catálogo da CAMF."),
            ("anexo", "removido",
             "SAIU. Era um campo de 7 valores (Anexo I.1, I.2, I.3...). A análise por anexo passa "
             "a sair de plano + meta."),
            ("categoria_atividade_id", "removido",
             "SAIU, com o catálogo junto. A meta passa a dar essa granularidade."),
            ("atividade_padrao_id", "removido",
             "SAIU, com o catálogo junto. Era uma lista de 'atividades tipo' da CAMF que nunca "
             "pegou — as ATIs sempre descreveram a atividade com o texto delas."),
            ("indica_ausencia_produto", "", "Marca que a atividade não gera produto."),
            ("indica_ausencia_indicador", "", "Marca que a atividade não tem indicador."),
            ("observacao", "", "Livre."),
        ],
        atencao=("As três colunas removidas eram classificações paralelas que se sobrepunham. "
                 "Agora existe UMA classificação: a meta. Se o seu script antigo preenchia "
                 "`anexo`, `categoria_atividade_id` ou `atividade_padrao_id`, apague essas linhas "
                 "— as colunas não existem mais e o INSERT falha."),
    ),

    # -------------------------------------------------------------- 3. orcamento_rubrica
    dict(
        tabela="orcamento_rubrica",
        titulo="Orçamento do plano por tipo de despesa",
        mudanca="GRANULARIDADE: SEMESTRE → MÊS",
        peso="alta",
        resumo="O orçamento do plano inteiro, por rubrica, mês a mês. Nenhum script no formato "
               "antigo roda aqui sem edição.",
        unico="(plano, ano, mes, nivel_3)",
        colunas=[
            ("id", "", "Chave primária."),
            ("plano_id", "", "A que plano o orçamento pertence."),
            ("ano", "", "Ano da competência."),
            ("mes", "alterado",
             "ERA `semestre` (1 ou 2). Agora é o mês (1 a 12). Motivo: a auditoria externa "
             "(Ernst & Young) confere orçado contra realizado mês a mês, e com dado semestral a "
             "conferência não fechava."),
            ("nivel_1 / nivel_2", "", "Os níveis superiores da SUA taxonomia de rubrica. Opcionais."),
            ("nivel_3", "",
             "O nome da rubrica como VOCÊ a chama — '2.10 Locação de escritórios', "
             "'6.1 Combustível'. Obrigatório, e entra na chave única."),
            ("rubrica_padrao_id", "",
             "A classificação grossa da CAMF (23 valores) que corresponde à sua rubrica. É o que "
             "permite comparar ATIs entre si, já que cada uma tem taxonomia própria."),
            ("valor", "", "O valor orçado para essa rubrica, nesse mês."),
            ("valor_nao_alocado_atividades", "",
             "A parte do valor que ainda não foi distribuída entre atividades."),
            ("observacao", "", "Livre."),
        ],
        atencao=("Esta tabela e `orcamento_atividade` descrevem O MESMO DINHEIRO, vistos por eixos "
                 "diferentes — uma por tipo de despesa, outra por atividade. Cada uma soma o valor "
                 "contratado do plano. Somar as duas conta o orçamento em dobro."),
    ),

    # -------------------------------------------------------------- 4. orcamento_atividade
    dict(
        tabela="orcamento_atividade",
        titulo="Orçamento por atividade",
        mudanca="GRANULARIDADE: SEMESTRE → MÊS",
        peso="alta",
        resumo="O mesmo orçamento da tabela anterior, mas quebrado por atividade em vez de por "
               "tipo de despesa.",
        unico="(atividade, rubrica_padrao, ano, mes)",
        colunas=[
            ("id", "", "Chave primária."),
            ("ano", "", "Ano da competência."),
            ("mes", "alterado", "ERA `semestre`. Mesma mudança de `orcamento_rubrica`."),
            ("atividade_id", "", "A atividade orçada."),
            ("rubrica_padrao_id", "", "A rubrica da CAMF. Entra na chave única."),
            ("valor", "", "Valor orçado para essa atividade, nessa rubrica, nesse mês."),
            ("observacao", "", "Livre."),
        ],
        atencao=("A chave única exige rubrica. Se o seu plano dá o total por atividade/mês sem "
                 "quebrar por rubrica, use uma rubrica genérica e registre isso na observação — "
                 "assim fica explícito que o detalhamento por rubrica ainda está por fazer."),
    ),

    # -------------------------------------------------------------- 5. funcionario
    dict(
        tabela="funcionario",
        titulo="A pessoa — sem nome, só o código",
        mudanca="SEM MUDANÇA · já validado com script real",
        peso="media",
        resumo="A base de todo o RH: cargo, pagamento e timesheet apontam para cá.",
        unico="(instituicao, identificador)",
        colunas=[
            ("id", "", "Chave primária. Use a sua faixa de IDs."),
            ("instituicao_id", "", "A sua ATI."),
            ("identificador", "",
             "O código interno que VOCÊ usa para a pessoa. Nunca mandamos nome — o banco não tem "
             "coluna de nome de funcionário, de propósito."),
            ("dt_contratacao", "", "Data de admissão."),
            ("dt_demissao", "", "Data de desligamento. Vazio para quem está ativo."),
            ("tipo_demissao_id", "", "Motivo do desligamento — catálogo da CAMF. Opcional."),
            ("saldo_anterior_13", "", "Saldo de 13º trazido do ciclo anterior."),
            ("saldo_anterior_ferias", "", "Saldo de férias trazido do ciclo anterior."),
            ("saldo_anterior_rescisao", "", "Saldo de rescisão trazido do ciclo anterior."),
            ("saldo_anterior_total", "", "Soma dos saldos anteriores."),
            ("observacao", "", "Livre."),
        ],
    ),

    # -------------------------------------------------------------- 6. rateio_planejado
    dict(
        tabela="rateio_planejado",
        titulo="Como um funcionário se divide entre os planos",
        mudanca="TABELA NOVA",
        peso="media",
        resumo="Percentual fixo de cada pessoa em cada plano, para o ciclo inteiro. Não muda mês "
               "a mês — se mudar de verdade, edite a linha.",
        unico="(funcionario, plano)",
        colunas=[
            ("id", "", "Chave primária."),
            ("funcionario_id", "novo", "A pessoa."),
            ("plano_id", "novo", "O plano."),
            ("percentual", "novo", "Quanto do tempo dela é daquele plano."),
            ("observacao", "novo", "Livre."),
        ],
        atencao=("Os percentuais de uma pessoa PODEM NÃO SOMAR 100%. O que falta normalmente é a "
                 "fatia do plano 'Processo', financiado por processo judicial à parte, que a CAMF "
                 "não acompanha. Exemplo real: 62% Anexo I.1 + 8% Remanescente + 30% Processo. "
                 "Não 'corrija' para fechar em 100."),
    ),

    # -------------------------------------------------------------- resto
    dict(
        tabela="funcionario_custo",
        titulo="Custo mensal planejado de cada pessoa",
        mudanca="SEM MUDANÇA",
        peso="baixa",
        resumo="~40 colunas de folha planejada (salário, encargos, benefícios, provisões), uma "
               "linha por funcionário/mês. Idêntica ao banco antigo. O par realizado é "
               "`funcionario_pagamento`, em ati_acomp — comparar os dois é a checagem de orçado "
               "contra realizado de pessoal.",
        unico="(funcionario, ano, mes)",
        colunas=[],
    ),
    dict(
        tabela="planejamento_atividade",
        titulo="Horas planejadas de uma pessoa numa atividade",
        mudanca="SEM MUDANÇA",
        peso="baixa",
        resumo="Carga horária prevista por funcionário/atividade/mês. O par realizado é o "
               "`timesheet`. O banco antigo já usava mês aqui, não semestre.",
        unico="(atividade, funcionario, ano, mes)",
        colunas=[],
    ),
    dict(
        tabela="detalhe_atividade  ·  detalhe_atividade_rubrica",
        titulo="Detalhamento de um período dentro da atividade",
        mudanca="SEM MUDANÇA",
        peso="baixa",
        resumo="Rollup por período: público-alvo, instrumentos metodológicos, número de reuniões e "
               "de pessoas por modalidade, mais a distribuição do orçamento por rubrica. Na "
               "prática, o espaço participativo (bloco 4) cobre isso com mais precisão.",
        unico="(atividade, nome)",
        colunas=[],
    ),
]

# =============================================================================================
# ati_acomp — o que foi EXECUTADO. É o que a ATI já enviava por script.
# =============================================================================================

ATI_ACOMP = [
    # -------------------------------------------------------------- 1. espaço participativo
    dict(
        tabela="espaco_participativo",
        titulo="O encontro em si — estrutura nova",
        mudanca="REESTRUTURADA · 4 COLUNAS NOVAS · 1 REMOVIDA · DATA VIROU INÍCIO+FIM",
        peso="alta",
        resumo="Uma linha por encontro realizado: reunião de conselho, comissão, visita técnica, "
               "atendimento. Redesenhada em agosto/2026 a partir do arquivo que a CAMF já recebe.",
        unico="—",
        colunas=[
            ("id", "", "Chave primária. Use a sua faixa de IDs."),
            ("atividade_id", "alterado",
             "A atividade PRINCIPAL do encontro. Passou a ser OBRIGATÓRIA. As demais atividades, "
             "quando o encontro cobre mais de uma pauta, vão em `espaco_participativo_atividade`. "
             "A meta sai daqui por atividade → meta; não existe campo de meta nesta tabela."),
            ("categoria_espaco_participativo_id", "",
             "O tipo de encontro — catálogo da CAMF, já vem com 13 valores no arquivo .sql."),
            ("modalidade", "", "Presencial / Virtual / Híbrida."),
            ("regiao_id", "", "A região do encontro."),
            ("dt_inicio", "novo",
             "Início, COM DATA E HORA. Substitui o campo único de data que existia antes."),
            ("dt_fim", "novo",
             "Fim, com data e hora. Encontros que atravessam vários dias são aceitos, e o "
             "atendimento de escritório agregado por mês inteiro também — não é preciso quebrar "
             "em um registro por dia."),
            ("municipio", "novo",
             "Texto livre. Aceita mais de um município na mesma célula, como já vem hoje "
             "('Paraopeba, Caetanópolis')."),
            ("num_participantes", "", "Total de participantes."),
            ("num_profissionais_ati", "",
             "Total de profissionais da ATI. Deve bater com a soma das quantidades em "
             "`espaco_participativo_profissional`, quando você mandar o detalhe."),
            ("pauta", "", "O que estava previsto para o encontro."),
            ("encaminhamentos", "novo",
             "O QUE FICOU DECIDIDO. É diferente de pauta — pauta é o que se pretendia tratar, "
             "encaminhamento é o que se resolveu."),
            ("demandas", "novo", "A demanda específica levantada no encontro."),
            ("origem_demanda", "novo",
             "De onde veio a demanda — 'Demanda de Atingidos', 'Demanda de Outros Atores'. Texto "
             "por enquanto; pode virar catálogo se os valores se estabilizarem."),
            ("comunidade_id", "removido",
             "SAIU. Era uma ligação única com uma comunidade, e perdia o dado: o real traz VÁRIAS "
             "comunidades por encontro, cada uma com quantas pessoas vieram. Virou a tabela "
             "`espaco_participativo_comunidade`."),
            ("observacao", "", "Livre."),
        ],
    ),

    # -------------------------------------------------------------- 2. as 3 tabelas novas
    dict(
        tabela="espaco_participativo_comunidade",
        titulo="Quantas pessoas de cada comunidade vieram",
        mudanca="TABELA NOVA",
        peso="alta",
        resumo="Uma linha por comunidade presente no encontro. Normaliza o que você já manda como "
               "texto: 'Shopping da Minhoca: 19;Lagoinha: 4;Quilombo da Pontinha: 2'.",
        unico="(espaco_participativo, comunidade)",
        colunas=[
            ("id", "", "Chave primária."),
            ("espaco_participativo_id", "novo", "O encontro."),
            ("comunidade_id", "novo",
             "A comunidade, do catálogo `camf.comunidade` — que já vem com 78 nomes no arquivo, "
             "extraídos do que você mesmo já reporta. Se faltar alguma, avise a CAMF."),
            ("num_pessoas", "novo", "Quantas pessoas daquela comunidade vieram a esse encontro."),
        ],
        atencao=("Confira o município de cada comunidade no catálogo que enviamos. Ele foi deduzido "
                 "do arquivo e é APROXIMAÇÃO — a maior parte dos nomes aparece junto de mais de um "
                 "município. Corrigir isso é um pedido concreto da CAMF para a sua equipe."),
    ),
    dict(
        tabela="espaco_participativo_atividade",
        titulo="As atividades secundárias do encontro",
        mudanca="TABELA NOVA",
        peso="alta",
        resumo="Quando uma reunião longa cobre mais de uma pauta, a atividade principal fica no "
               "encontro e as demais entram aqui. Uma linha por atividade extra.",
        unico="(espaco_participativo, atividade)",
        colunas=[
            ("id", "", "Chave primária."),
            ("espaco_participativo_id", "novo", "O encontro."),
            ("atividade_id", "novo", "Uma das atividades secundárias tratadas."),
        ],
        atencao=("Este vínculo diz quais outras atividades foram tratados no encontro, não onde o "
                 "dinheiro foi gasto."),
    ),
    dict(
        tabela="espaco_participativo_profissional",
        titulo="A equipe que executou, por função",
        mudanca="TABELA NOVA",
        peso="alta",
        resumo="Normaliza o que você já manda como texto: 'Facilitador: 2;Relatoria: 1;"
               "Acompanhamento técnico: 1'. Uma linha por função.",
        unico="(espaco_participativo, funcao)",
        colunas=[
            ("id", "", "Chave primária."),
            ("espaco_participativo_id", "novo", "O encontro."),
            ("funcao", "novo",
             "O nome da função, como a sua ATI a chama. Texto livre — não há catálogo fechado, "
             "porque cada ATI usa a sua nomenclatura."),
            ("quantidade", "novo", "Quantos profissionais naquela função."),
        ],
    ),

    # -------------------------------------------------------------- 3. timesheet
    dict(
        tabela="timesheet",
        titulo="Horas por atividade — atenção à chave",
        mudanca="1 COLUNA REMOVIDA · CHAVE ÚNICA ALTERADA",
        peso="alta",
        resumo="Horas trabalhadas por pessoa, por dia, numa atividade. Deixou de ser opcional "
               "neste ciclo — é exigência formal da CAMF.",
        unico="(funcionario, dt_timesheet, atividade)",
        colunas=[
            ("id", "", "Chave primária. Use a sua faixa de IDs."),
            ("funcionario_id", "", "Quem trabalhou."),
            ("atividade_id", "", "Em que atividade."),
            ("dt_timesheet", "", "Em que dia."),
            ("horas_realizadas", "", "Quantas horas."),
            ("indica_rateio_padrao", "removido",
             "SAIU. Marcava que as horas seguiam o rateio padrão em vez de apontamento "
             "individual. Ela TINHA uso no ciclo anterior, e saiu porque o rateio padrão passou a "
             "viver só em `rateio_planejado`, que é por funcionário × plano — o lugar certo para "
             "um percentual que não muda a cada apontamento. Se o seu script mandava essa coluna, "
             "TIRE: ela não existe mais e o INSERT falha."),
            ("produto_padrao_id", "removido",
             "SAIU. O produto deixou de qualificar o apontamento de horas."),
        ],
    ),

    # -------------------------------------------------------------- 4. participante
    dict(
        tabela="participante  ·  espaco_participativo_participante",
        titulo="Quem participou, sem identificar a pessoa",
        mudanca="TABELAS NOVAS",
        peso="media",
        resumo="`participante` guarda o ID que a SUA ATI já usa para cada pessoa atingida; a "
               "tabela de vínculo diz quem esteve em qual encontro. Normaliza a lista separada "
               "por ponto-e-vírgula que você já manda.",
        unico="(instituicao, id_externo)  ·  (espaco_participativo, participante)",
        colunas=[
            ("instituicao_id", "novo", "A sua ATI — cada uma mantém a própria numeração."),
            ("id_externo", "novo",
             "O ID da pessoa no SEU sistema. Só o código: o banco não guarda nome, endereço nem "
             "qualquer dado que identifique a pessoa."),
            ("espaco_participativo_id / participante_id", "novo",
             "O vínculo: uma linha por pessoa por encontro."),
        ],
        atencao=("Isto é o que permite medir alcance real e recorrência — antes só existia o total "
                 "agregado, que dizia quantas pessoas vieram mas nunca se eram as mesmas."),
    ),

    # -------------------------------------------------------------- 5. conta_bancaria
    dict(
        tabela="conta_bancaria",
        titulo="Contas do plano",
        mudanca="1 COLUNA NOVA",
        peso="media",
        resumo="Quem preenche é a CAMF, não a ATI — mas o `lancamento` que você envia aponta para "
               "cá, então vale conhecer.",
        unico="—",
        colunas=[
            ("plano_id", "", "A que plano a conta pertence."),
            ("finalidade", "novo",
             "Operacional / Fundo de Reserva / Reserva Trabalhista. As três não são "
             "intercambiáveis: a Reserva Trabalhista é de uso exclusivo para rescisões, e o Fundo "
             "de Reserva é aplicação que existe desde 2023, sem novos aportes."),
            ("saldo_inicial_extrato, nome, dt_abertura, dt_encerramento, nome_diretorio", "",
             "Identificação e saldo de abertura da conta."),
        ],
    ),

    # -------------------------------------------------------------- 6. lancamento
    dict(
        tabela="lancamento",
        titulo="O que foi pago — despesa, folha ou transferência",
        mudanca="1 COLUNA NOVA (tipo) · 1 FK NOVA · 4 COLUNAS VIRARAM CONDICIONAIS",
        peso="alta",
        resumo="Cada pagamento realizado. Deixou de ser só 'despesa por atividade': agora a "
               "coluna `tipo` diz o que o lançamento é, e as demais colunas passam a ser "
               "exigidas ou proibidas conforme o tipo. É o realizado que corresponde ao "
               "`orcamento_atividade` planejado.",
        unico="(conta, data, fornecedor, documento, valor, competência, dispêndio, atividade, descrição)",
        atencao=("OS TRÊS TIPOS, e o que cada um exige:\n\n"
                 "· 'despesa' (o padrão) — EXIGE atividade, fornecedor e valor_atividade. É o "
                 "comportamento de antes desta mudança.\n\n"
                 "· 'folha' — folha de pagamento. NÃO PODE ter atividade, e não precisa de "
                 "fornecedor. O detalhe por pessoa vai em `funcionario_pagamento`, e a ligação "
                 "entre os dois é a COMPETÊNCIA (AAAAMM) — não há coluna nova para isso. "
                 "Se você lançava a folha numa atividade criada só para preencher o campo, "
                 "PARE: agora ela é recusada, e o campo aceita vazio.\n\n"
                 "· 'transferencia' — movimento entre as suas próprias contas. EXIGE "
                 "`conta_bancaria_destino_id`; não pode ter atividade nem fornecedor. Vai em UMA "
                 "linha só, com origem e destino — não lance duas, uma em cada conta.\n\n"
                 "SE O SEU SCRIPT NÃO MANDAR A COLUNA `tipo`, o lançamento entra como 'despesa'. "
                 "Nenhum script já escrito deixa de funcionar por causa desta mudança."),
        colunas=[
            ("id", "", "Chave primária. Use a sua faixa de IDs."),
            ("tipo", "novo",
             "'despesa', 'folha' ou 'transferencia'. Se omitir, grava 'despesa'. É esta coluna "
             "que decide quais das demais são exigidas — ver o aviso abaixo da tabela."),
            ("conta_bancaria_id", "", "De qual conta saiu."),
            ("conta_bancaria_destino_id", "novo",
             "Para onde o dinheiro foi. SÓ em lançamento de tipo 'transferencia', e obrigatória "
             "nele. Nos outros tipos tem de ficar vazia."),
            ("descricao", "", "Descrição da despesa."),
            ("dt_lancamento", "", "Data do pagamento."),
            ("competencia", "", "Competência no formato AAAAMM."),
            ("fornecedor_id", "alterado",
             "Quem recebeu. Passou a ser OPCIONAL: exigido em 'despesa', proibido em "
             "'transferencia', dispensado em 'folha'."),
            ("num_documento", "", "Número da nota/documento fiscal."),
            ("valor_lancamento", "", "Valor TOTAL do documento."),
            ("valor_atividade", "alterado",
             "A parte desse valor atribuída a ESTA atividade. Os dois campos existem porque uma "
             "nota pode ser rateada entre várias atividades — nesse caso, uma linha por atividade, "
             "com o mesmo `valor_lancamento` e `valor_atividade` diferentes. Passou a ser "
             "OPCIONAL: exigido só em 'despesa'."),
            ("indica_dispendio", "", "Marca se é despesa. Ver o aviso abaixo."),
            ("rubrica_ati", "alterado",
             "O nome da rubrica como VOCÊ a chama. Texto livre. Aceita vazio desde 09/2026, "
             "porque transferência entre contas não tem rubrica."),
            ("rubrica_padrao_id", "", "A classificação da CAMF. Opcional."),
            ("atividade_id", "alterado",
             "Em que atividade o dinheiro foi gasto. Passou a aceitar VAZIO: exigida em "
             "'despesa' e PROIBIDA em 'folha' e 'transferencia'. Era obrigatória, e era por isso "
             "que a folha precisava de uma atividade inventada só para preencher o campo."),
            ("observacao", "", "Livre."),
        ],
    ),

    # -------------------------------------------------------------- 7. RH executado
    dict(
        tabela="funcionario_cargo",
        titulo="Cargo ocupado",
        mudanca="SEM MUDANÇA · já validado com script real",
        peso="baixa",
        resumo="Uma linha por funcionário/mês, porque cargo e carga horária mudam ao longo do "
               "vínculo. Campos: carga horária, cargo (texto seu) + cargo_padrao (catálogo CAMF), "
               "CBO, percentual de atuação no acordo, departamento, equipe e classificação de RH.",
        unico="(funcionario, ano, mes)",
        colunas=[],
    ),
    dict(
        tabela="funcionario_pagamento  ·  funcionario_pagamento_detalhe",
        titulo="A folha efetivamente paga",
        mudanca="SEM MUDANÇA · já validado com script real",
        peso="baixa",
        resumo="`funcionario_pagamento` traz o resumo do mês (proventos, benefícios, encargos, "
               "13º, férias, rescisão, custo total de RH e uso de saldos anteriores). O `_detalhe` "
               "abre os mesmos números linha a linha (INSS, IRRF, FGTS, vales, planos). Ambas "
               "idênticas ao banco antigo. O par planejado é `funcionario_custo`, em ati_orc.",
        unico="(funcionario, ano, mes)",
        colunas=[],
    ),
    dict(
        tabela="fornecedor",
        titulo="Quem recebeu o pagamento",
        mudanca="ALTERADO · cnpj e cep viraram texto",
        peso="média",
        resumo="CNPJ, nome, endereço, cidade, estado e CEP. Único por (instituição, CNPJ) — o "
               "mesmo CNPJ pode aparecer para ATIs diferentes, cada uma com o seu cadastro. "
               "Precisa existir antes do lançamento que o referencia.",
        unico="(instituicao, cnpj)",
        atencao="cnpj e cep passaram de número para TEXTO. Mande os dois entre aspas: "
                "'12345678000199' e '35774000'. Dois motivos: o CNPJ é alfanumérico desde 2026 "
                "(aceita letras) e, como número, o CEP perdia o zero à esquerda — 01310-100 virava "
                "1310100. Sem pontuação nos dois.",
        colunas=[],
    ),
    dict(
        tabela="conta_bancaria_documento  ·  conta_bancaria_extrato",
        titulo="Tabelas REMOVIDAS do banco",
        mudanca="TABELAS REMOVIDAS",
        peso="baixa",
        resumo="Guardavam o anexo do extrato (XLS/PDF/CSV por competência) e o extrato bruto linha "
               "a linha. Saíram em setembro/2026 porque foram usadas no ciclo ANTERIOR e "
               "abandonadas desde então: o último registro é de outubro de 2023, e no ciclo "
               "2025-2027 não houve nenhum. O extrato bancário chega à CAMF em PDF por fora do "
               "sistema. Se o seu script tocava nelas, tire — as tabelas não existem mais. A "
               "`conta_bancaria` em si CONTINUA, e o `lancamento` continua apontando para ela.",
        unico="—",
        colunas=[],
    ),
    dict(
        tabela="detalhe_atividade_comunidade  ·  detalhe_atividade_grupo_social",
        titulo="Tabelas herdadas, pouco usadas",
        mudanca="SEM MUDANÇA",
        peso="baixa",
        resumo="Ligam um detalhamento de atividade às comunidades e grupos sociais alcançados — em "
               "boa parte substituídas, na prática, pelo espaço participativo. Mantidas no schema, "
               "sem prioridade.",
        unico="—",
        colunas=[],
    ),
]
