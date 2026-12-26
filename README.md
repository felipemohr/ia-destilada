# IA Destilada

Site publicado: <https://felipemohr.github.io/ia-destilada/>

Site estático da newsletter, em português do Brasil. HTML, CSS e JavaScript puros, sem dependências nem recursos externos. O gerador usa só a biblioteca padrão do Python 3.9 ou posterior.

## Comando diário

```bash
python3 build.py --import PASTA_DOS_JSONS_REVISADOS
```

Ele valida todos os JSONs da pasta, copia os novos ou alterados para `content/` (só os campos públicos conhecidos, sem mudar o texto) e gera o site em `dist/`. Se algum arquivo tiver erro, nada é alterado. O comando nunca apaga edições já importadas. Coloque na pasta de origem somente edições aprovadas para publicação, porque o repositório é público.

Sem `--import`, `python3 build.py` só gera o site a partir de `content/`.

## Abrir no computador

```bash
python3 build.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory dist
```

Acesse <http://127.0.0.1:8000/>. Abrir `dist/index.html` direto do disco não funciona, pois o navegador bloqueia a leitura dos dados.

## Publicar no GitHub Pages

Feito uma única vez:

1. Criar um repositório **público** e vazio no GitHub.
2. Em **Settings → Pages → Build and deployment**, escolher **GitHub Actions** como origem.
3. Nesta pasta:

```bash
git init -b main
git add .
git commit -m "Site da newsletter"
git remote add origin https://github.com/USUARIO/REPOSITORIO.git
git push -u origin main
```

O fluxo em `.github/workflows/pages.yml` roda os testes, gera `dist/` e publica em `https://USUARIO.github.io/REPOSITORIO/`. Todos os endereços do site são relativos, então ele funciona nesse subcaminho.

Depois, a cada dia:

```bash
python3 build.py --import PASTA_DOS_JSONS_REVISADOS
git add content
git commit -m "Edição do dia"
git push
```

Se não houver nada novo, o `git commit` termina sem criar registro.

## Formato da edição diária

Um arquivo por dia, `AAAA-MM-DD.json`, com `id` igual à data, `title`, `window_start` e `window_end` (ISO com fuso), `reading_minutes` (0 a 10), `note` opcional (nota interna: fica no acervo e não aparece no site) e `items`. Cada item tem `title`, `category`, `event_date`, `summary`, `significance`, `sources` (`label` e `url`), e opcionalmente `caveat` e `group`.

`group` aceita: `Modelos`, `Agentes e ferramentas`, `Pesquisa e ciência`, `Infraestrutura`, `Segurança e alinhamento`, `Mercado e governança`.

Só endereços `http` e `https` viram links. Arquivos cujo `id` não é uma data são ignorados com aviso.

## Formato do resumo da semana

Opcional. A semana vai de domingo a sábado. O arquivo pode ficar direto em `content/weekly/AAAA-MM-DD.json` (data do domingo que abre a semana) ou entrar por `--import`, que aceita mais de uma pasta.

| Campo | Obrigatório | Conteúdo |
|---|---|---|
| `week_start` | sim | Domingo que abre a semana, `AAAA-MM-DD` |
| `title` | sim | Título |
| `intro` | não | Abertura, texto simples |
| `highlights` | sim | Lista com pelo menos um destaque |
| `highlights[].title` | sim | Título do destaque |
| `highlights[].text` | sim | Texto simples |
| `highlights[].days` | não | Datas da própria semana, que viram links para as edições |
| `highlights[].sources` | não | Lista de `label` e `url` |

```json
{
  "week_start": "2026-01-04",
  "title": "EXEMPLO: título do resumo",
  "intro": "EXEMPLO: abertura.",
  "highlights": [
    {"title": "EXEMPLO", "text": "EXEMPLO.", "days": ["2026-01-05"],
     "sources": [{"label": "Referência", "url": "https://example.org/"}]}
  ]
}
```

Sem arquivo para a semana, a página mostra que ainda não há resumo.

## Como o site funciona

- **Endereços:** `#/dia/2026-12-23`, `#/dia/2026-12-23/<código da matéria>`, `#/semana/2026-12-20`, `#/mes/2026-12`, `#/tudo`, `#/resumo/2026-12-13`, `#/salvas`. Busca e grupo entram como `?q=texto&g=0`.
- **Link de matéria:** o código vem do endereço da primeira fonte. Corrigir o título ou mudar a ordem não quebra o link; trocar a primeira fonte quebra.
- **Dados:** `data/index.json` lista as datas. Cada mês é um arquivo baixado só quando necessário. A busca em todo o histórico baixa todos os meses.
- **Lidas e salvas:** ficam no `localStorage` do aparelho. Não há sincronização, e limpar os dados do navegador apaga as marcas.
- **Sem conexão:** o service worker busca sempre na rede primeiro. Sem rede, mostra o que já foi visto; meses nunca abertos não ficam disponíveis.
- **Conexão instável:** cada download tem prazo (8, 15 e 30 segundos) e três tentativas. Enquanto isso aparece “Carregando as notícias”; se nada der certo, aparece o botão para tentar de novo.
- **Navegação:** as setas em Dia, Semana e Resumo vão para a semana anterior ou seguinte que tenha edições. Em Dia, o site mantém o mesmo dia da semana ou abre a edição mais próxima dele. O calendário abre sobre a página e fecha com Esc, com um clique fora ou ao escolher um dia.
- **Equipe:** a partir de 1240 px de largura, os agentes ficam de pé nas laterais, fixos na borda de baixo da tela. Em telas menores, sem espaço lateral, ficam no fim da página. Nome e função aparecem ao passar o mouse, tocar ou usar Tab. Em telas de toque, o nome fica sempre visível.
- **Ícone:** desenhado por `tools/make_icons.py`.
- **Preview de links:** `src/preview-agentes.jpg` (1200 x 630) é a imagem que aparece ao compartilhar o site. Os aplicativos guardam a imagem pelo endereço: ao trocá-la, use outro nome de arquivo e atualize `build.py` e `src/index.html`.

## Créditos e licenças

- **Logo e ícone:** contornos da fonte [Emblema One](https://fonts.google.com/specimen/Emblema+One), licença SIL Open Font License 1.1.
- **Mascotes** (`src/equipe/`): são do OpenBot, sob a licença [PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0). Só podem ser usados sem fins comerciais. Se o site passar a ter anúncios, assinatura ou outro uso comercial, retire os mascotes ou obtenha uma licença. O aviso exigido acompanha as imagens em `src/equipe/LICENCA.txt`.

> Required Notice: Copyright 2026 Synthetify Labs spółka z ograniczoną odpowiedzialnością.
> Required Notice: For a commercial license, contact licenses@openbot.run.

## Testes

```bash
python3 -m unittest discover -s tests -v
```

Os exemplos em `tests/fixtures/` são fictícios e não entram no site.
