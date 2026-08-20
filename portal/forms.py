from django import forms


def form_class_para(tabela, instituicoes):
    """Monta um ModelForm dinâmico pra uma Tabela do registro (portal/tabelas.py):
    - FKs em `fk_restritas` só mostram opções da(s) instituição(ões) do usuário logado — e o
      Django já rejeita sozinho (ValidationError, não erro de servidor) se alguém tentar forçar
      no POST o ID de um registro de outra instituição, porque o queryset do campo não contém
      esse ID.
    - Campo `instituicao` direto (fornecedor, funcionario) não aparece no form — é setado
      automaticamente pra instituição do usuário logado, tanto pra não deixar a ATI escolher
      (nem por engano, nem de propósito) quanto pra validação de duplicidade considerar a
      instituição certa.
    - **Checagem manual de `unique_together`** (ex.: dois fornecedores com o mesmo CNPJ na mesma
      instituição): o Django, por padrão, PULA a validação automática de `unique_together` quando
      qualquer campo da combinação está fora da lista de campos do form — é exatamente o caso do
      `instituicao` aqui (setado automático, não aparece no form). Sem essa checagem manual, a
      duplicata só seria barrada tarde demais, como erro cru de banco (`IntegrityError`) em vez de
      mensagem amigável no formulário — por isso ela existe.
    """
    tem_instituicao_direta = tabela.tem_instituicao_direta

    class _TabelaForm(forms.ModelForm):
        class Meta:
            model = tabela.model
            fields = tabela.campos_form

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            for nome, resolver in tabela.fk_restritas.items():
                if nome in self.fields:
                    self.fields[nome].queryset = resolver(instituicoes)
            if tem_instituicao_direta and 'instituicao' not in tabela.campos_form and not self.instance.pk:
                self.instance.instituicao = instituicoes.first()

        def clean(self):
            cleaned_data = super().clean()
            if self.errors:
                return cleaned_data
            for grupo in tabela.model._meta.unique_together:
                filtro = {}
                for campo_nome in grupo:
                    if campo_nome in cleaned_data:
                        filtro[campo_nome] = cleaned_data[campo_nome]
                    elif campo_nome == 'instituicao' and tem_instituicao_direta:
                        filtro['instituicao'] = self.instance.instituicao
                    else:
                        filtro = None
                        break
                if filtro is None:
                    continue
                qs = tabela.model.objects.filter(**filtro)
                if self.instance.pk:
                    qs = qs.exclude(pk=self.instance.pk)
                if qs.exists():
                    raise forms.ValidationError(
                        f'Já existe um {tabela.nome.lower()} com esses valores de '
                        f'{", ".join(grupo)} — confira se não é duplicado.'
                    )
            return cleaned_data

    _TabelaForm.__name__ = f'{tabela.slug.title()}Form'
    return _TabelaForm
