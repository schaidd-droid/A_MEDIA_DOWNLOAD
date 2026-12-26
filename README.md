# A Media Download

Programa da família **A Media** para baixar vídeos/áudios públicos
(YouTube, Instagram, TikTok e qualquer site que o yt-dlp suporte),
converter para **MP3 320 kbps**, ouvir na playlist estilo Winamp e
pré-visualizar no PVW. Versões para **Windows** e **Mac**, com o logo
**A Media Download Studio** no topo da janela e como ícone do app.

## Novidades da v1.2.1 (imagem do preview no Windows)

- Relato 2026-12-26: num notebook Windows, vídeo baixado do YouTube
  não aparecia no preview; Instagram/TikTok (H.264) apareciam. O
  player do Windows (Media Foundation) depende de extensões para
  VP9/AV1/HEVC, que nem toda máquina tem.
- A proteção do Mac v1.2.0 agora vale também no Windows:
  apresentação por frames próprios (QVideoSink), direto só H.264
  8-bit 4:2:0 confirmado pelo probe, proxy compatível automático
  (H.264 High yuv420p avc1 + AAC, cacheado) para o resto, watchdog
  som-sem-imagem e linha diagnóstica sob o PVW.
- Download prefere H.264/AAC por faixa de resolução, sem trocar um
  4K/1080p VP9/AV1 por H.264 de faixa menor em silêncio.
- Prova final no notebook do Alan: abrir o vídeo do YouTube que não
  aparecia e conferir imagem + som, com `frames` subindo no
  diagnóstico.

## Novidades da v1.2.0 (imagem do preview no Mac)

- Na v1.1.2 o relato no MacBook foi: **o som tocava, a imagem não
  aparecia e nenhum erro era mostrado**. A v1.2.0 troca a forma de
  apresentar o vídeo no Mac e fecha os buracos que permitiam esse
  preto silencioso:
- **Apresentação por frames próprios no Mac**: o programa recebe os
  frames do player (QVideoSink) e desenha a imagem ele mesmo no PVW,
  sem depender do widget de vídeo nativo do macOS
  (QVideoWidget/AVPlayerLayer). Pausado, o último frame fica na tela.
  Play/pause/timeline/volume/VU seguem sincronizados com o áudio.
  No Windows nada muda (segue o player aprovado).
- **Só H.264 8-bit comprovado toca direto**: HEVC (a tag `hev1` comum
  em arquivo mesclado é recusada em silêncio pelo player do Mac: áudio
  toca, vídeo preto), H.264 10-bit, VP9/AV1/WebM/MKV e qualquer
  arquivo cujo codec não foi confirmado vão para o **proxy de preview**
  H.264 High yuv420p + AAC (cacheado, original intacto).
- **Watchdog sem imagem**: se estiver tocando e nenhum frame for
  apresentado em poucos segundos, o programa gera o proxy
  automaticamente; se nem o proxy apresentar imagem, mostra o erro
  nomeado. Nunca mais preto silencioso.
- **Diagnóstico sob o PVW**: linha pequena com player, codec, rota
  (direta/proxy), tamanho do vídeo, frames apresentados e luminância
  — se algo falhar, uma foto dessa linha diz exatamente onde parou.
- Layout/tela cheia do Mac, português, progresso e contador como na
  v1.1.2. A prova final é no MacBook: abrir o vídeo que só tocava o
  som e conferir imagem + som no PVW, com `frames` subindo na linha
  de diagnóstico.

## Novidades da v1.1.2 (preview de vídeo no Mac)

- **O vídeo baixado agora toca e aparece no preview (PVW) do Mac.**
  Causa do defeito: nas builds não há libmpv, então o preview usa o
  player do sistema (AVFoundation no macOS), que não decodifica
  VP9/AV1/WebM/MKV — e o download podia gerar exatamente isso (ex.:
  MP4 com VP9 do YouTube). O resultado era preview preto e mudo, sem
  nenhum erro na tela.
- **Download já nasce compatível**: a seleção de formato prefere
  H.264 + AAC em MP4 na qualidade pedida (com fallback para o melhor
  formato quando não há H.264).
- **Proxy de preview automático**: se o arquivo (baixado ou local) for
  de um formato que o Mac não toca direto, o programa gera em segundo
  plano um proxy MP4 H.264/AAC com o ffmpeg embutido, mostrando
  "Preparando preview para o Mac… %" — e guarda em cache, então da
  segunda vez abre na hora. O arquivo original não é alterado.
- **Erros do preview nunca silenciosos**: formato não suportado,
  arquivo não encontrado etc. aparecem nomeados no PVW e no log.
- Pausado, o primeiro frame do vídeo aparece no preview (antes podia
  ficar preto até dar play).
- Windows sem mudança de comportamento; layout/tela cheia do Mac,
  progresso e contador como na v1.1.1. A prova final é no MacBook:
  baixar um vídeo e conferir imagem + som no PVW.

## Novidades da v1.1.1 (correção do Mac)

- **Abre em tela cheia no Mac**: a janela já abre maximizada ocupando a
  tela do MacBook (com a barra de menu visível, igual aos outros
  programas da família — não é o fullscreen de espaço próprio).
- **Layout sem corte nem sobreposição**: os painéis da direita
  ("Arquivos baixados" e playlist Winamp) não ficam mais espremidos com
  botões cortados. Causa: as duas colunas exigiam ~762px de largura
  mínima, mas recebiam ~493px numa tela de 1440px — os quatro botões de
  arquivo eram espremidos para ~55px cada. Agora eles ficam em grade
  2×2, os botões do Winamp são elásticos, o topo/logo é mais baixo e as
  proporções dos painéis são validadas ao restaurar (configuração salva
  degenerada da v1.1.0 volta ao padrão em vez de cortar o conteúdo).
- **Redimensionar responde**: o layout responsivo não recarrega mais o
  logo a cada movimento da janela.
- **Português por padrão nos dois sistemas**: idioma salvo sem escolha
  explícita (ex.: espanhol por cliques acidentais no botão 🌐) volta
  para português uma vez; trocar pelo botão continua valendo.
- A prova final é na tela do Mac: medido em 1440×855/900, 1280×800 e
  1024×640 sem controle cortado (ver `test_layout_mac.py`).

## Novidades da v1.1.0

- **Progresso de download de verdade**: a barra e a porcentagem avançam
  durante todo o download — não ficam mais paradas em 1% até o fim.
  Causa do defeito: o comando do yt-dlp usava `--print`, que suprime
  todas as linhas de progresso; agora o app pede o progresso detalhado
  (`--no-quiet --progress` + modelo legível por máquina).
- **Marcadores no rodapé**: porcentagem, tamanho baixado/total,
  velocidade, fragmento (quando é HLS), parte 1/2 (vídeo+áudio),
  item da playlist, **tempo decorrido** (contando a cada segundo) e
  **tempo restante** estimado. Sem tamanho total conhecido, a barra
  mostra atividade indeterminada em vez de um número congelado.
- Fases de pós-processamento nomeadas no rodapé: "Juntando vídeo +
  áudio (ffmpeg)…" e "Convertendo para MP3 320 kbps (ffmpeg)…",
  com o contador de tempo andando.
- Conversão local para MP3 também com porcentagem real e contador.
- **Versão Mac** (`.app` com ícone, assinatura ad-hoc) além da Windows.
- **yt-dlp e ffmpeg embutidos** nas duas versões: não precisa instalar
  nada. O preview PVW usa Qt Multimedia nas builds (o MPV continua
  sendo usado se estiver instalado ao rodar pelo código-fonte).

## Como baixar (Windows e Mac)

1. Abra a aba **Actions** do repositório e clique na build mais recente
   ("Build Windows app" ou "Build macOS app").
2. Na seção **Artifacts**, baixe `A_Media_Download_windows`
   (o `A_Media_Download.exe`) ou `A_Media_Download_mac` (o `.zip` com o
   `A_Media_Download.app`).
3. **Windows**: se o SmartScreen barrar, clique em
   **"Mais informações" → "Executar assim mesmo"**.
4. **Mac**: descompacte o `.zip`, arraste o app para onde quiser e, na
   primeira abertura, clique com o **botão direito → Abrir** (o app não
   é notarizado pela Apple; isso é normal nos programas da família).

## Onde ficam os arquivos

- Downloads e MP3 convertidos: `Documentos/A_Media_Download/Downloads`
  (nos dois sistemas).
- Configurações: `Documentos/A_Media_Download/config.json`.

## Como usar

1. Cole o link público do vídeo/áudio e clique em **Info** para conferir
   título e duração.
2. Escolha a qualidade (melhor, 1080p, 720p ou **somente áudio → MP3
   320 kbps**) e clique em **Baixar**. Acompanhe os marcadores no rodapé.
3. Para converter um arquivo da máquina para MP3 320, use o botão de
   conversão ou arraste o arquivo para a playlist.
4. Clique num arquivo baixado para ver/ouvir no PVW; os MP3 tocam na
   playlist estilo Winamp (loop, volume, tempo regressivo).

Baixe apenas conteúdo público e respeite os direitos de quem publicou.

## Rodando pelo código-fonte

```
python -m pip install -r requirements.txt
python A_Media_Download.py
python A_Media_Download.py --versao
```

## Histórico

- **v1.2.1** (2026-12-26): mesma proteção de preview do Mac no
  Windows (frames próprios, proxy p/ VP9/AV1/HEVC, watchdog,
  diagnóstico) após relato de YouTube sem imagem num notebook.
- **v1.2.0** (2026-12-16): imagem do preview no Mac (apresentação por
  frames próprios via QVideoSink, só H.264 8-bit comprovado direto,
  HEVC/10-bit/probe incerto via proxy, watchdog som-sem-imagem e
  diagnóstico sob o PVW). Relato da v1.1.2: som tocava, imagem não,
  sem erro.
- **v1.1.2** (2026-12-16): preview de vídeo no Mac (download prefere
  H.264/AAC, proxy automático p/ VP9/AV1/WebM/MKV, erros nomeados).
- **v1.1.1** (2026-12-16): correção de layout do Mac (abre maximizada/
  tela cheia, painéis sem corte, resize responsivo, português padrão).
- **v1.1.0** (2026-12-15): progresso/marcadores/contador de tempo
  corrigidos, versão Mac, yt-dlp + ffmpeg embutidos, logo/ícone nos
  dois sistemas.
- **v1.0.x**: versão original do Alan (download, MP3 320, playlist
  Winamp, PVW), preservada em `A_Media_Download.original.py` no
  projeto local.
