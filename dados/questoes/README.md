# Banco de prática do Ektiva

O catálogo `questoes.json` contém as questões exibidas em `/questoes`. O campo `numero` identifica o item nas respostas e no histórico. Use números novos para acrescentar itens e preserve os números já usados.

As questões 101 a 1000 são exercícios autorais de múltipla escolha. `prova` indica o estilo de referência para o filtro e `caderno` identifica exclusivamente o item autoral no formato `EK-0101` a `EK-1000`. Esses códigos são internos ao Ektiva e as siglas não atribuem o enunciado, o gabarito ou qualquer edição à instituição. Há 58 estilos de vestibulares, provas seriadas, seleções técnicas e concursos militares. Algumas questões partilham um texto-base ou exploram o mesmo conceito com outros dados e situações.

Cada item usa `area`, `lingua`, `competencia`, `habilidade` e `dificuldade` nos campos existentes. As competências e habilidades são classificações editoriais baseadas na matriz do Inep. Os estilos com formatos diferentes foram convertidos para cinco alternativas (A a E), com uma resposta e um comentário. As questões novas usam `imagem: null`.

Os filtros exibem rótulos resumidos da matriz por área. Por exemplo, `matematica:H16` seleciona proporcionalidade em Matemática. Links com códigos antigos como `H16` continuam aceitos. Grafias equivalentes de áreas e idiomas são unificadas na busca.

## Referências consultadas para os estilos e a classificação

- [Matriz de Referência do Inep](https://download.inep.gov.br/download/enem/matriz_referencia.pdf) e [provas do ENEM](https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/enem/provas-e-gabaritos).
- [Acervo FUVEST](https://www.fuvest.br/acervo-vestibular/), [CEV/UECE](https://www.cev.uece.br/vestibular20261/), [UVA](https://www.uva.ce.gov.br/2026/11/27/vestibular-uva-2027-1/) e [CEV/URCA](https://www.urca.br/cev/processo-seletivo-2027-1/).
- [Provas anteriores do ITA](https://www.vestibular.ita.br/provas.htm), [concursos de admissão do IME](https://vestibular.ime.eb.br/cfg/), [AFA e EPCAR](https://www.fab.mil.br/ingresso/provas.html), [EEAR](https://ingresso.eear.fab.mil.br/SOO/home/provas_anteriores.php?sigla_conc=%25) e [Escola Naval](https://www.marinha.mil.br/sspm/escola-naval/a-en-provag).
- [UERJ](https://sistema.vestibular.uerj.br/portal_vestibular_uerj/busca_rapida/provas_e_gabaritos.html), [UFPR](https://petlitoralsocial.ufpr.br/provas-anteriores/), [UFSC](https://treinandoparaovestibular.coperve.ufsc.br/) e [UEM](https://www.cvu.uem.br/provas-gabaritos.html).
