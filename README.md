# Painel de journals: MPEs, empreendedorismo e produtividade

Acompanha top journals de economia, fields ligados a micro e pequenas empresas e os working papers do NBER e do IZA.
O **Small Business Economics** é acompanhado em detalhe: todos os artigos entram, com tema, método, país estudado e marcação de online first.

- **Painel:** GitHub Pages (pasta `site/`), com busca, filtros e aba dedicada ao SBE.
- **E-mail semanal:** toda segunda às 8h (Brasília), com "Novos no SBE" e "Potencialmente interessantes".

## Como funciona

| Arquivo | O que faz |
|---|---|
| `config/fontes.yaml` | Lista de journals e working papers. Para incluir um journal, adicione uma linha com o ID do OpenAlex. |
| `config/temas.yaml` | Temas, palavras-chave e pesos da nota de relevância; métodos usados no SBE. |
| `coletor/coletar.py` | Coleta no OpenAlex (journals e NBER) e no site do IZA. `--historico` refaz a carga completa. |
| `coletor/gerar_site.py` | Gera `site/dados.json` só com os artigos ligados aos temas (SBE e journals de empreendedorismo entram sempre). |
| `coletor/enviar_email.py` | Monta e envia o e-mail com os itens vistos pela primeira vez nos últimos 7 dias. |
| `.github/workflows/atualizar.yml` | Roda tudo toda segunda e publica o painel. |
| `data/artigos.json` | Base completa (um artigo por linha). |

## Configuração (uma vez)

1. **Pages:** Settings → Pages → Source: *GitHub Actions*. (Em conta gratuita, o Pages exige repositório público.)
2. **E-mail:** crie uma senha de app do Gmail em https://myaccount.google.com/apppasswords e cadastre em Settings → Secrets and variables → Actions:
   - `SMTP_USUARIO`: o endereço Gmail que envia
   - `SMTP_SENHA`: a senha de app
   - `EMAIL_PARA` (opcional): destinatários separados por vírgula; se vazio, envia para o próprio `SMTP_USUARIO`
3. Para testar: Actions → *Atualizar painel e enviar e-mail* → *Run workflow* (marque "Enviar o e-mail").

## Ajustes comuns

- Limite de relevância do e-mail: variável `EMAIL_NOTA_MINIMA` (padrão 6) no workflow.
- Limite para entrar no painel: `NOTA_MINIMA` em `coletor/gerar_site.py` (padrão 4).
- Observação: parte dos artigos da Springer (SBE, JPA) e da Elsevier vem sem resumo das bases abertas; esses são classificados pelo título.
