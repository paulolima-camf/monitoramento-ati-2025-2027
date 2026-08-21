# Como tirar o diagrama ER pelo DBeaver

> Passo a passo para gerar o diagrama do banco e exportar a imagem. Complementa o
> `manage.py gerar_diagrama_er`, que produz a versão em Mermaid a partir dos models.
>
> Escrito para o **DBeaver 26.x em português**, que é o do Paulo.

## Os nomes em português confundem

Quase toda documentação do DBeaver está em inglês, e a interface traduzida usa outros rótulos.
O de-para que importa:

| Documentação em inglês | Na sua interface |
|---|---|
| **Database Navigator** | **Conexões** — a aba do painel esquerdo, onde estão as conexões |
| ER Diagram | **Diagrama** |
| Window | **Janela** |
| Preferences | **Preferências** |
| File → Export | **Arquivo → Exportar** |

O "Database Navigator" que a documentação manda procurar **é a aba "Conexões"**, e ela já vem
aberta. A aba **Projects** costuma estar do lado dela.

---

## Antes: a conexão precisa estar funcionando

Se der **"Public Key Retrieval is not allowed"**, é o MySQL 8 com `caching_sha2_password`. O
servidor guarda um cache de autenticação; quando ele é limpo — o que acontece toda vez que a senha
do usuário muda —, o driver JDBC precisa buscar a chave pública do servidor, e recusa fazer isso
por padrão em conexão sem SSL.

Na conexão, *Editar conexão*:

- **aba Main** → conferir a senha;
- **aba Driver properties** → `allowPublicKeyRetrieval` = `true`; se houver `useSSL`, deixar `false`.

É seguro aqui porque o banco é `localhost` — a conexão não sai da máquina. Num banco remoto, o
certo seria habilitar SSL em vez disso.

---

## Caminho 1 — o banco inteiro, em 3 cliques

Serve para olhar, não para enviar.

1. Na aba **Conexões**, abra `monitoramento_ati (LOCAL)` → **Bancos de dados** →
   `monitoramento_ati_2025_2027`.
2. **Duplo clique no nome do banco** — clique simples só seleciona; é o duplo que abre o editor.
3. No editor, escolha a aba **Diagrama** (fica ao lado de *Propriedades* e *Dados*).

> A mesma aba **Diagrama** existe quando você abre **uma tabela**: mostra só ela e as vizinhas
> diretas. É útil para entender uma tabela específica, não para o desenho geral.

O DBeaver monta sozinho. São **77 tabelas e ~100 chaves estrangeiras**: o layout automático vira um
novelo em que não se segue uma linha. Por isso existe o caminho 2.

---

## Caminho 2 — só as tabelas que interessam (é este que se envia)

1. Vá para a aba **Projects**, ao lado de *Conexões* no painel esquerdo. Se não estiver
   visível: menu **Janela** → *Mostrar view* → **Projects**.
2. Dentro do projeto há a pasta **ER Diagrams**. Clique direito → **Create New ER Diagram**.
3. Dê um nome (ex.: `ATI - tabelas que a assessoria preenche`) e escolha a conexão.
4. Na árvore, **marque só as tabelas da lista abaixo** e conclua.

### As 13 que a ATI preenche

| Grupo | Tabelas |
|---|---|
| **Orçamento** | `ati_orc_meta`<br>`ati_orc_atividade`<br>`ati_orc_orcamento_rubrica`<br>`ati_orc_orcamento_atividade` |
| **Acompanhamento** | `ati_acomp_fornecedor`<br>`ati_acomp_lancamento` |
| **RH** | `ati_orc_funcionario`<br>`ati_orc_funcionario_custo`<br>`ati_orc_rateio_planejado`<br>`ati_orc_planejamento_atividade`<br>`ati_acomp_funcionario_cargo`<br>`ati_acomp_funcionario_pagamento`<br>`ati_acomp_timesheet` |

### Mais os 11 catálogos que elas referenciam

Sem eles as chaves estrangeiras ficam apontando para o nada e o diagrama fica com linhas soltas:

```
ati_acomp_conta_bancaria      ati_camf_plano
ati_camf_cargo_padrao         ati_camf_regiao
ati_camf_cbo                  ati_camf_rubrica_padrao
ati_camf_classificacao_atividade   ati_camf_situacao_atividade
ati_camf_classificacao_rh     ati_camf_tipo_demissao
ati_camf_instituicao
```

São **24 caixas** no total. Cabe numa folha e dá para seguir cada linha.

---

## Deixar legível antes de exportar

Três ajustes que mudam muito o resultado:

**Mostrar só as chaves.** Menu **Janela** → **Preferências** → *Editors* → *ER Diagrams* →
*Show attributes*: troque de `All` para **`Keys only`**. Com `ati_orc_funcionario_custo` (~40 colunas de folha) isso é
a diferença entre legível e ilegível. Se preferir por diagrama, clique direito no fundo e procure
as opções de exibição de atributos.

**Desembaraçar.** Clique direito no fundo do diagrama → **Layout** (ou o botão de auto-layout na
barra). Rode depois de qualquer mudança.

**Agrupar à mão.** O auto-layout não sabe o que é assunto. Vale arrastar as caixas para deixar
orçamento, RH e financeiro em blocos separados — é o que faz alguém entender o desenho em vez de
só olhar.

---

## Exportar a imagem

Clique direito no fundo do diagrama → **Exportar diagrama** (ou *Export diagram*; em algumas
versões fica em **Arquivo → Exportar**).

| Formato | Quando usar |
|---|---|
| **SVG** | Documento e envio. É vetorial: a pessoa dá zoom sem borrar |
| **PNG** | Slide, ou quem vai só olhar |
| JPEG / BMP / GIF | Não usar — comprimem texto fino e o nome das colunas fica sujo |

O diagrama fica salvo no projeto do DBeaver. Da próxima vez é só reabrir e reexportar — não precisa
remarcar as 24 tabelas.

---

## Três formas, e quando usar cada uma

| | DBeaver | `gerar_diagrama_er` | `gerar_diagrama_drawio` |
|---|---|---|---|
| **Sai como** | imagem (SVG/PNG) | Mermaid num `.md` | arquivo `.drawio` |
| **Layout** | automático, por proximidade de FK | automático | **calculado por assunto** |
| **Arrasta caixa?** | sim | não | **sim, no app.diagrams.net** |
| **Envelhece?** | sim — schema muda, ninguém reexporta | não, sai dos models | não, sai dos models |

**Para enviar a uma ATI, use o `.drawio`.** É o único que junta as duas coisas: o layout é
calculado aqui, agrupado pelo caminho que o dado percorre (o planejado, as pessoas, o dinheiro),
e ainda assim dá para arrastar e exportar no <https://app.diagrams.net> — gratuito e sem conta.

    python manage.py gerar_diagrama_drawio --saida "c:\...\dumps\NACAB"

O comando tem **dois modos**:

| | `--modo resumo` (padrão) | `--modo colunas` |
|---|---|---|
| **O que mostra** | uma caixa por tabela, com o que ela é | **toda coluna**: tipo, PK/FK, para onde a FK aponta e se é obrigatória |
| **Tamanho** | ~1.100px, cabe numa folha | ~1.830px, 197 colunas em 13 tabelas |
| **Para quem** | explicar o sistema a quem chega | quem está escrevendo o script de carga |

No modo `colunas`, cada FK diz o destino na própria linha. Verde é FK para outra tabela do
desenho; cinza é FK para catálogo da CAMF, que já vem preenchido no dump — nesses a linha não é
puxada, porque cruzaria o desenho inteiro sem informar mais do que o texto já diz.

Depois: abra o app.diagrams.net, *Open Existing Diagram*, escolha o arquivo. Exporte em
*File > Export as > PNG/SVG/PDF*.

O DBeaver continua útil para inspecionar o banco de verdade — inclusive tabela por tabela, com a
aba *Diagrama* de cada uma.
