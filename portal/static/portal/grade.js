/*
 * Grade tipo planilha do portal — JS puro, sem biblioteca nenhuma.
 *
 * O projeto serve os próprios estáticos e não usa CDN, então nada de dependência externa aqui.
 * São três comportamentos, e só:
 *
 *  1. adicionar / remover linha (clonando a última linha e limpando os valores);
 *  2. colar um bloco do Excel (TSV) a partir da célula clicada, criando linhas se faltar;
 *  3. renumerar os `name=` dos campos depois de qualquer mudança, pra o POST chegar contíguo
 *     (c-0-..., c-1-..., m-0-2026-5, ...) — é o que o `portal/grade.py` espera ler;
 *  4. somar o total de cada mês no rodapé, ao vivo — só na grade mês a mês.
 *
 * Validação de verdade continua no servidor: aqui não se decide o que é válido, só se preenche.
 * A única checagem local é a de colagem em `<select>` (avisar que "Serviços" não existe na lista
 * é melhor do que deixar a célula vazia sem explicar por quê).
 */
(function () {
  'use strict';

  var form = document.getElementById('grade-form');
  if (!form) { return; }
  var corpo = document.getElementById('grade-corpo');
  var campoNumLinhas = document.getElementById('num-linhas');

  function linhas() {
    return Array.prototype.slice.call(corpo.querySelectorAll('tr.glinha'));
  }

  function camposDaLinha(tr) {
    return Array.prototype.slice.call(tr.querySelectorAll('input[data-nome-base], select[data-nome-base]'));
  }

  /* Renumera tudo: data-idx, o número visível e o `name` de cada campo. */
  function renumerar() {
    linhas().forEach(function (tr, i) {
      tr.setAttribute('data-idx', String(i));
      var num = tr.querySelector('.gnum');
      if (num) { num.textContent = String(i + 1); }
      camposDaLinha(tr).forEach(function (campo) {
        campo.name = campo.getAttribute('data-nome-base').replace('__I__', String(i));
      });
    });
    campoNumLinhas.value = String(linhas().length);
  }

  function limparCelula(td) {
    td.classList.remove('gcel-erro');
    Array.prototype.slice.call(td.querySelectorAll('.gcel-msg')).forEach(function (m) { m.remove(); });
  }

  function novaLinha() {
    var todas = linhas();
    var modelo = todas[todas.length - 1];
    if (!modelo) { return null; }
    var copia = modelo.cloneNode(true);
    Array.prototype.slice.call(copia.querySelectorAll('td.gcel')).forEach(limparCelula);
    camposDaLinha(copia).forEach(function (campo) {
      if (campo.tagName === 'SELECT') {
        campo.selectedIndex = 0;
        Array.prototype.slice.call(campo.options).forEach(function (o) { o.removeAttribute('selected'); });
      } else {
        campo.value = '';
        campo.removeAttribute('value');
      }
    });
    corpo.appendChild(copia);
    return copia;
  }

  function adicionar(qtd) {
    var ultima = null;
    for (var i = 0; i < qtd; i++) { ultima = novaLinha() || ultima; }
    renumerar();
    return ultima;
  }

  function garantirLinhas(total) {
    var faltam = total - linhas().length;
    if (faltam > 0) { adicionar(faltam); }
  }

  /* ------------------------------------------------------------------ botões */

  form.addEventListener('click', function (ev) {
    var alvo = ev.target.closest('[data-acao]');
    if (!alvo) { return; }
    var acao = alvo.getAttribute('data-acao');
    if (acao === 'add') {
      ev.preventDefault();
      var nova = adicionar(parseInt(alvo.getAttribute('data-qtd'), 10) || 1);
      if (nova) {
        var primeiro = camposDaLinha(nova)[0];
        if (primeiro) { primeiro.focus(); }
      }
    } else if (acao === 'remover') {
      ev.preventDefault();
      var tr = alvo.closest('tr.glinha');
      if (!tr) { return; }
      var seguinte = tr.nextElementSibling;
      if (seguinte && seguinte.classList.contains('glinha-erro')) { seguinte.remove(); }
      if (linhas().length === 1) {
        /* nunca deixar a grade sem nenhuma linha — senão não há de onde clonar */
        camposDaLinha(tr).forEach(function (c) { c.value = ''; if (c.tagName === 'SELECT') { c.selectedIndex = 0; } });
        Array.prototype.slice.call(tr.querySelectorAll('td.gcel')).forEach(limparCelula);
      } else {
        tr.remove();
      }
      renumerar();
      recalcularTotais();
    }
  });

  /* ------------------------------------------------------------------ colar do Excel */

  /* Acentuação e caixa não podem atrapalhar o casamento com a lista: "SERVIÇOS" tem que achar
     "Serviços". `normalize('NFD')` separa o acento da letra e o regex tira o acento. */
  function chave(txt) {
    return String(txt == null ? '' : txt)
      .normalize('NFD').replace(/[̀-ͯ]/g, '')
      .trim().toLowerCase();
  }

  function marcarErroLocal(td, mensagem) {
    limparCelula(td);
    td.classList.add('gcel-erro');
    var div = document.createElement('div');
    div.className = 'gcel-msg';
    div.textContent = mensagem;
    td.appendChild(div);
  }

  function preencherCampo(campo, texto) {
    var td = campo.closest('td');
    if (campo.tagName !== 'SELECT') {
      campo.value = texto;
      if (td) { limparCelula(td); }
      return;
    }
    var alvo = chave(texto);
    if (alvo === '') { campo.selectedIndex = 0; if (td) { limparCelula(td); } return; }
    var opcoes = Array.prototype.slice.call(campo.options);
    var achou = opcoes.find(function (o) { return o.value === texto.trim(); })
      || opcoes.find(function (o) { return chave(o.textContent) === alvo; })
      || opcoes.find(function (o) { return chave(o.textContent).indexOf(alvo) === 0; })
      || opcoes.find(function (o) { return alvo.length >= 3 && chave(o.textContent).indexOf(alvo) !== -1; });
    if (achou) {
      campo.value = achou.value;
      if (td) { limparCelula(td); }
    } else if (td) {
      marcarErroLocal(td, 'Não achei "' + texto.trim() + '" na lista — escolha à mão.');
    }
  }

  /* "a\tb\nc\td" -> [['a','b'],['c','d']]. Ignora a linha final vazia que o Excel sempre manda. */
  function parseTSV(texto) {
    var linhasTexto = texto.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n');
    while (linhasTexto.length && linhasTexto[linhasTexto.length - 1] === '') { linhasTexto.pop(); }
    return linhasTexto.map(function (l) { return l.split('\t'); });
  }

  corpo.addEventListener('paste', function (ev) {
    var campo = ev.target;
    if (!campo || !campo.getAttribute || !campo.getAttribute('data-nome-base')) { return; }
    var texto = (ev.clipboardData || window.clipboardData).getData('text');
    if (texto.indexOf('\t') === -1 && texto.indexOf('\n') === -1) { return; }  /* célula única: comportamento normal */
    ev.preventDefault();

    var bloco = parseTSV(texto);
    var trInicial = campo.closest('tr.glinha');
    var linhaInicial = linhas().indexOf(trInicial);
    var colunaInicial = camposDaLinha(trInicial).indexOf(campo);

    garantirLinhas(linhaInicial + bloco.length);
    var todas = linhas();
    bloco.forEach(function (valores, i) {
      var tr = todas[linhaInicial + i];
      if (!tr) { return; }
      var campos = camposDaLinha(tr);
      valores.forEach(function (valor, j) {
        var destino = campos[colunaInicial + j];
        if (destino) { preencherCampo(destino, valor); }
      });
    });
    renumerar();
    recalcularTotais();
  });

  /* Enter dentro da grade não deve enviar o formulário sem querer — desce uma linha, como no
     Excel. Salvar é só pelo botão. */
  corpo.addEventListener('keydown', function (ev) {
    if (ev.key !== 'Enter' || ev.target.tagName === 'TEXTAREA') { return; }
    if (!ev.target.getAttribute || !ev.target.getAttribute('data-nome-base')) { return; }
    ev.preventDefault();
    var tr = ev.target.closest('tr.glinha');
    var indice = camposDaLinha(tr).indexOf(ev.target);
    var todas = linhas();
    var proxima = todas[todas.indexOf(tr) + 1] || adicionar(1);
    if (proxima) {
      var destino = camposDaLinha(proxima)[indice];
      if (destino) { destino.focus(); }
    }
  });


  /* ------------------------------------------------------------------ total por mês (rodapé)
   * Só existe na grade mês a mês. Conferir 1.088 linhas sem um total na tela obriga a pessoa a
   * salvar e ir na tela de conferência para descobrir que errou um dígito.
   * A soma aqui é de conferência visual — quem valida de verdade continua sendo o servidor.
   */
  function paraNumero(texto) {
    var s = String(texto || '').trim().replace(/[R$\s]/g, '');
    if (!s) { return 0; }
    if (s.indexOf(',') !== -1) { s = s.replace(/\./g, '').replace(',', '.'); }
    var n = parseFloat(s);
    return isNaN(n) ? 0 : n;
  }

  function formatar(n) {
    return n.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  var celulasTotal = Array.prototype.slice.call(document.querySelectorAll('[data-total]'));

  function recalcularTotais() {
    if (!celulasTotal.length) { return; }
    celulasTotal.forEach(function (td) {
      var chave = td.getAttribute('data-total');           /* ex.: m-2026-5 */
      var soma = 0;
      Array.prototype.slice.call(corpo.querySelectorAll('td[data-col="' + chave + '"] input'))
        .forEach(function (input) { soma += paraNumero(input.value); });
      td.textContent = formatar(soma);
    });
  }

  if (celulasTotal.length) {
    corpo.addEventListener('input', recalcularTotais);
    recalcularTotais();
  }

  renumerar();
  recalcularTotais();
})();
