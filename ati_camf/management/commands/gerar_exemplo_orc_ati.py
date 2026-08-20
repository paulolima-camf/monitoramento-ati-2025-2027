# -*- coding: utf-8 -*-
"""Renderiza o `exemplo_orc.sql` de uma ATI a partir do modelo parametrizado.

POR QUE ESTE COMANDO EXISTE
---------------------------
O modelo (`exemplo_envio/exemplo_orc_modelo.sql`) é o roteiro que a ATI segue para popular o
`ati_orc` por script. Ele nasceu escrito para a NACAB, com os ids dela embutidos nos INSERT de
exemplo — inclusive `plano_id = 4`, que **só existe no dump da NACAB**. Mandar esse arquivo para o
IBGP faria o script falhar com erro de chave estrangeira na mão deles.

Cada ATI precisa da sua versão, com:
  - o **bloco de milhão** dela nos ids de exemplo (nunca AUTO_INCREMENT — ver CLAUDE.md);
  - o `instituicao_id`, os `plano_id` e o `regiao_id` reais do dump que ela recebeu.

Tudo é lido do banco, não hardcoded: se um plano for recadastrado com outro id, o exemplo
acompanha.

BLOCOS DE ID — atenção
----------------------
    ADAI 1 · NACAB 2 · Guaicuy 4 · IBGP 5

Confirmado pelo Paulo em 18/08/2026, seguindo `demandas.md` (Fase 3.3). O `CLAUDE.md` da raiz do
workspace trazia IBGP e ADAI **trocados** (IBGP=1, ADAI=5) — e o modelo antigo também. Se
encontrar a versão trocada em algum lugar, é a errada.

Uso:
    python manage.py gerar_exemplo_orc_ati --ati NACAB --saida "C:\\...\\dumps\\NACAB"
    python manage.py gerar_exemplo_orc_ati --ati IBGP  --saida "..." --bloco-id 5
"""

import pathlib

from django.core.management.base import BaseCommand, CommandError

from ati_camf.models import instituicao, instituicao_regiao, plano

MODELO = pathlib.Path(__file__).resolve().parents[3] / "exemplo_envio" / "exemplo_orc_modelo.sql"

# Bloco de milhão reservado a cada ATI. Ver docstring — não confiar no CLAUDE.md da raiz.
BLOCOS = {"ADAI": "1", "NACAB": "2", "GUAICUY": "4", "IBGP": "5"}


class Command(BaseCommand):
    help = "Gera o exemplo_orc.sql de uma ATI, com o bloco de ID e os ids de plano dela."

    def add_arguments(self, parser):
        parser.add_argument("--saida", required=True, help="Pasta de destino (fora do repositório)")
        parser.add_argument("--ati", required=True, help="Nome (ou parte) da ATI")
        parser.add_argument("--bloco-id", default=None,
                            help="Sobrepõe o bloco padrão da tabela BLOCOS")

    def handle(self, *args, **opts):
        if not MODELO.exists():
            raise CommandError(f"Modelo não encontrado: {MODELO}")

        alvo = opts["ati"].strip()
        inst = instituicao.objects.filter(nome__icontains=alvo, tipo="ATI").first()
        if inst is None:
            disponiveis = ", ".join(
                instituicao.objects.filter(tipo="ATI").values_list("nome", flat=True))
            raise CommandError(f"ATI '{alvo}' não encontrada. Disponíveis: {disponiveis}")

        bloco = opts["bloco_id"] or BLOCOS.get(inst.nome.upper())
        if not bloco:
            raise CommandError(
                f"Sem bloco de ID conhecido para '{inst.nome}'. Informe --bloco-id.")

        planos = list(plano.objects.filter(instituicao=inst).order_by("id"))
        if not planos:
            raise CommandError(
                f"'{inst.nome}' não tem plano cadastrado — rode cadastrar_atis_2025_2027 primeiro.")

        regioes = list(instituicao_regiao.objects.filter(instituicao=inst)
                       .select_related("regiao").order_by("regiao__codigo"))
        if not regioes:
            raise CommandError(f"'{inst.nome}' não tem região vinculada.")

        # A primeira região é a que vai nos INSERT de exemplo; as demais entram como observação,
        # porque o Guaicuy é a única ATI com duas (R4 e R5) e a pessoa precisa saber que pode usar
        # as duas na coluna `atividade.regiao`.
        regiao_principal = regioes[0].regiao
        if len(regioes) > 1:
            outras = ", ".join(r.regiao.codigo for r in regioes[1:])
            rotulo_regiao = f"{regiao_principal.codigo}  (você também atende {outras})"
        else:
            rotulo_regiao = regiao_principal.codigo

        linhas_plano = "\n".join(
            f"--    plano_id       = {p.id}    {p.nome}" for p in planos)

        texto = MODELO.read_text(encoding="utf-8")
        for chave, valor in (
                ("{{B}}", bloco),
                ("{{ATI}}", inst.nome),
                ("{{INST}}", str(inst.id)),
                ("{{PLANO}}", str(planos[0].id)),
                ("{{LINHAS_PLANO}}", linhas_plano),
                ("{{REGIAO}}", str(regiao_principal.id)),
                ("{{REGIAO_ROTULO}}", rotulo_regiao)):
            texto = texto.replace(chave, valor)

        if "{{" in texto:
            sobrou = {l.strip() for l in texto.splitlines() if "{{" in l}
            raise CommandError(f"Placeholder não substituído: {sobrou}")

        pasta = pathlib.Path(opts["saida"])
        pasta.mkdir(parents=True, exist_ok=True)
        destino = pasta / "exemplo_orc.sql"
        # newline='\n': o modelo é LF e o arquivo vai para bancos MySQL — não deixar o Python
        # converter para CRLF só porque estamos no Windows.
        with open(destino, "w", encoding="utf-8", newline="\n") as saida:
            saida.write(texto)

        self.stdout.write(self.style.SUCCESS(f"Exemplo gerado: {destino}"))
        self.stdout.write(f"  ATI:         {inst.nome} (instituicao_id={inst.id})")
        self.stdout.write(f"  bloco de ID: {bloco}  ->  {bloco}000001, {bloco}000002, ...")
        self.stdout.write(f"  regiao:      {rotulo_regiao} (id={regiao_principal.id})")
        for p in planos:
            self.stdout.write(f"  plano:       id={p.id} ({p.nome})")
