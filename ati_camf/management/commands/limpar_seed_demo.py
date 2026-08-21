# -*- coding: utf-8 -*-
"""
Apaga o dado de demonstração do Instituto Guaicuy criado pelo `seed_demo`, deixando no banco só
os dois planos REAIS da NACAB.

Contexto (reunião de 13/08, resposta do Paulo na P6): *"em planos eu preciso que tenha só dois
registros, um do anexo 1 e outro da participação informada. No banco local eu tenho 4 registros...
porque você fez isso?"*

Os 2 planos "a mais" são os do Guaicuy, criados pelo `seed_demo` como exemplo completo — não são
dado real. `plano` tem FK obrigatória pra `instituicao` e unique_together (instituicao, nome), ou
seja, plano é *a instância do plano de uma ATI*, com `valor_contratado` próprio. Não existe "o
Anexo I.1" genérico, e transformar `plano` num catálogo global de 2 linhas quebraria o valor
contratado por ATI e deixaria meta/atividade/conta_bancaria sem dono — isso NÃO é feito aqui, é
outra conversa.

Reversível: `python manage.py seed_demo` recria tudo.

⚠️ Só mexe em dado do Guaicuy (instituição id=2) e no que pendura nos planos dele. Nunca toca em
NACAB, nem em catálogo da CAMF.

Uso:
    python manage.py limpar_seed_demo --dry-run
    python manage.py limpar_seed_demo
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from ati_camf.management.commands._guarda_producao import (
    argumento_forcar, exigir_ambiente_de_desenvolvimento,
)

from ati_camf.models import instituicao, plano, plano_parcela
from camf.models import comunidade
from ati_orc.models import (
    atividade, funcionario, funcionario_custo, indicador, indicador_atividade,
    meta, orcamento_atividade, orcamento_rubrica, planejamento_atividade,
    produto, produto_atividade, rateio_planejado,
    detalhe_atividade, detalhe_atividade_rubrica,
)
from ati_acomp.models import (
    conta_bancaria, espaco_participativo, espaco_participativo_participante,
    funcionario_cargo, funcionario_pagamento, funcionario_pagamento_detalhe,
    fornecedor, lancamento, timesheet,
)
# O seed_demo também cria o lado CAMF do acompanhamento (evento, avaliações). Sem isso o delete
# de `atividade`/`plano` bate em ProtectedError — aconteceu de verdade na primeira execução.
from camf.models import (
    atividade_avaliacao, avaliacao_desempenho_ati, evento, evento_atividade,
    evento_comunidade, evento_documento, evento_instituicao, evento_ocorrencia,
    funcionario_camf_evento, plano_avaliacao,
)


class Command(BaseCommand):
    help = "Apaga o dado de demonstração do Guaicuy, deixando só os 2 planos reais da NACAB."

    def add_arguments(self, parser):
        argumento_forcar(parser)
        parser.add_argument("--dry-run", action="store_true", help="Só conta, não apaga")

    @transaction.atomic
    def handle(self, *args, **opts):
        exigir_ambiente_de_desenvolvimento(self, opts, 'apaga as linhas criadas pelo seed_demo')
        gyc = instituicao.objects.filter(nome__icontains="guaicuy").first()
        if gyc is None:
            raise CommandError("Instituição Guaicuy não encontrada.")

        # Todos os conjuntos são fixados por ID antes de qualquer delete. Filtro por travessia
        # (plano__in=..., atividade__in=...) é reavaliado a cada uso, e depois que o alvo do meio
        # some o queryset devolve vazio — a linha sobreviveria órfã em vez de ser apagada.
        planos = plano.objects.filter(
            id__in=list(plano.objects.filter(instituicao=gyc).values_list("id", flat=True))
        )
        ativs = atividade.objects.filter(
            id__in=list(atividade.objects.filter(plano__in=planos).values_list("id", flat=True))
        )
        funcs = funcionario.objects.filter(
            id__in=list(funcionario.objects.filter(instituicao=gyc).values_list("id", flat=True))
        )
        contas = conta_bancaria.objects.filter(
            id__in=list(conta_bancaria.objects.filter(plano__in=planos).values_list("id", flat=True))
        )
        det = detalhe_atividade.objects.filter(
            id__in=list(detalhe_atividade.objects.filter(atividade__in=ativs).values_list("id", flat=True))
        )

        # Eventos que o seed_demo criou pro Guaicuy (via as atividades dele). Os IDs são
        # materializados AGORA de propósito: assim que `evento_atividade` for apagado, o filtro
        # por travessia devolveria vazio e o `evento` sobreviveria órfão.
        evento_ids = list(
            evento.objects.filter(evento_atividade__atividade__in=ativs)
            .distinct().values_list("id", flat=True)
        )
        eventos = evento.objects.filter(id__in=evento_ids)

        produto_ids = list(
            produto.objects.filter(produto_atividade__atividade__in=ativs)
            .distinct().values_list("id", flat=True)
        )
        indicador_ids = list(
            indicador.objects.filter(indicador_atividade__atividade__in=ativs)
            .distinct().values_list("id", flat=True)
        )

        # Ordem: das folhas pra raiz, respeitando as FKs PROTECT.
        etapas = [
            # --- lado CAMF (acompanhamento) — precisa cair antes de atividade/plano
            ("atividade_avaliacao", atividade_avaliacao.objects.filter(atividade__in=ativs)),
            ("plano_avaliacao", plano_avaliacao.objects.filter(plano__in=planos)),
            ("avaliacao_desempenho_ati", avaliacao_desempenho_ati.objects.filter(plano__in=planos)),
            ("evento_atividade", evento_atividade.objects.filter(atividade__in=ativs)),
            ("evento_comunidade", evento_comunidade.objects.filter(evento__in=eventos)),
            ("evento_documento", evento_documento.objects.filter(evento__in=eventos)),
            ("evento_instituicao", evento_instituicao.objects.filter(evento__in=eventos)),
            ("evento_ocorrencia", evento_ocorrencia.objects.filter(evento__in=eventos)),
            ("funcionario_camf_evento", funcionario_camf_evento.objects.filter(evento__in=eventos)),
            ("evento", eventos),
            ("espaco_participativo_participante", espaco_participativo_participante.objects.filter(espaco_participativo__atividade__in=ativs)),
            ("espaco_participativo", espaco_participativo.objects.filter(atividade__in=ativs)),
            ("timesheet", timesheet.objects.filter(atividade__in=ativs)),
            ("lancamento", lancamento.objects.filter(atividade__in=ativs)),
            # funcionario_pagamento_detalhe aponta direto pra funcionario, não pra
            # funcionario_pagamento (conferido no model — não é a hierarquia que o nome sugere).
            ("funcionario_pagamento_detalhe", funcionario_pagamento_detalhe.objects.filter(funcionario__in=funcs)),
            ("funcionario_pagamento", funcionario_pagamento.objects.filter(funcionario__in=funcs)),
            ("funcionario_cargo", funcionario_cargo.objects.filter(funcionario__in=funcs)),
            ("funcionario_custo", funcionario_custo.objects.filter(funcionario__in=funcs)),
            ("rateio_planejado", rateio_planejado.objects.filter(plano__in=planos)),
            ("detalhe_atividade_rubrica", detalhe_atividade_rubrica.objects.filter(detalhe_atividade__in=det)),
            ("detalhe_atividade", det),
            ("orcamento_rubrica", orcamento_rubrica.objects.filter(plano__in=planos)),
            ("orcamento_atividade", orcamento_atividade.objects.filter(atividade__in=ativs)),
            ("planejamento_atividade", planejamento_atividade.objects.filter(atividade__in=ativs)),
            ("produto_atividade", produto_atividade.objects.filter(atividade__in=ativs)),
            ("indicador_atividade", indicador_atividade.objects.filter(atividade__in=ativs)),
            # IDs fixados antes: produto_atividade/indicador_atividade já terão sido apagados
            # quando estas etapas rodarem (mesmo motivo do `evento` acima).
            ("produto", produto.objects.filter(id__in=produto_ids)),
            ("indicador", indicador.objects.filter(id__in=indicador_ids)),
            ("conta_bancaria", contas),
            # fornecedor é escopado por instituição (não por plano) — por isso não aparecia na
            # varredura por travessia de plano/atividade. Vem depois de lancamento, que aponta
            # pra ele.
            ("fornecedor", fornecedor.objects.filter(instituicao=gyc)),
            ("atividade", ativs),
            ("meta", meta.objects.filter(plano__in=planos)),
            ("plano_parcela", plano_parcela.objects.filter(plano__in=planos)),
            ("funcionario", funcs),
            ("plano", planos),
        ]

        # `comunidade` NÃO é apagada: desde a decisão P7 ela é catálogo da CAMF, reutilizável, e
        # não pertence a um plano. As duas linhas que o seed_demo criou apontando pro plano do
        # Guaicuy são apenas DESVINCULADAS (plano = NULL) — o nome da comunidade continua válido.
        soltar_comunidade = comunidade.objects.filter(plano__in=planos)
        n_soltas = soltar_comunidade.count()
        if n_soltas:
            self.stdout.write(f"  {'comunidade (plano -> NULL)':35s} {n_soltas:5d}")
            if not opts["dry_run"]:
                soltar_comunidade.update(plano=None)

        total = 0
        for nome, qs in etapas:
            n = qs.count()
            total += n
            if n:
                self.stdout.write(f"  {nome:35s} {n:5d}")
            if not opts["dry_run"] and n:
                qs.delete()

        if opts["dry_run"]:
            self.stdout.write(self.style.WARNING(f"\n--dry-run: {total} linhas SERIAM apagadas."))
            return

        restantes = plano.objects.count()
        self.stdout.write(self.style.SUCCESS(
            f"\n{total} linhas apagadas. Planos restantes no banco: {restantes} "
            f"(esperado: 2, os dois da NACAB)."
        ))
        for p in plano.objects.select_related("instituicao"):
            self.stdout.write(f"  {p.instituicao.nome} | {p.nome} | {p.tipo_plano}".encode("ascii", "replace").decode())
