# Devlog — PS2 Toolkit

## Como tudo começou

Tudo nasceu de um problema bem prático: jogos de PS2 maiores que 4GB não
apareciam no OPL (Open PS2 Loader) quando copiados pra um pen drive
FAT32 — limitação clássica do sistema de arquivos, que não aceita
arquivos individuais acima desse tamanho.

As duas soluções possíveis eram formatar o pen drive em NTFS/exFAT (mais
simples, mas exige OPL atualizado) ou dividir o ISO no formato
`ul.cfg`/USBExtreme que o OPL também entende em FAT32 — o mesmo formato
que ferramentas antigas como o **USBUtil** e o **OPL Manager** usam.

## A ferramenta que já existia (e o problema dela)

O USBUtil (versão 2.2, de 2014) resolve exatamente isso, mas é **lento**
— ele processa e reescreve o arquivo inteiro em vez de só copiar. Foi
usado pra converter o primeiro jogo, mas ficou claro que valia a pena
construir algo próprio, mais rápido e sem depender de um binário antigo
de origem duvidosa.

## Descobrindo o formato ul.cfg

O formato `ul.cfg`/USBExtreme nunca foi documentado oficialmente pela
Sony nem pelo projeto OPL — foi todo mapeado por engenharia reversa pela
comunidade de homebrew. Pesquisando, encontramos:

- O layout binário do registro de 64 bytes que compõe o `ul.cfg`
  (nome de exibição, ID do jogo, número de partes, tipo de mídia).
- O algoritmo de CRC32 não-padrão que o OPL usa pra nomear os arquivos
  divididos (`ul.XXXXXXXX.ID_DO_JOGO.00`, `.01`, etc.), documentado num
  projeto open-source recente (`imadali120/PS2IsoManager`) que reimplementa
  o mesmo formato.
- Como extrair o Game ID (ex: `SLUS_123.45`) de dentro do próprio ISO,
  lendo o `SYSTEM.CNF` e procurando a linha `BOOT2`.

## Primeira versão: script de linha de comando

Com isso em mãos, veio o primeiro script Python (`ps2_ul_splitter.py`):
lê o ISO, calcula o CRC32 no padrão do OPL, divide o arquivo em partes de
1GiB, e escreve/atualiza o `ul.cfg`. Rodou dentro do Visual Studio, no
Developer PowerShell.

## Segunda versão: interface gráfica

Como digitar comando toda hora era chato, veio a versão com `tkinter`
(`ps2_ul_splitter_gui.py`): janela com seletor de arquivo, campos de
nome/ID/mídia, barra de progresso e log em tempo real — sem precisar de
nenhuma biblioteca extra além do que já vem com o Python.

## Virando um projeto de verdade: PS2 Toolkit

A partir daí o projeto foi reestruturado em módulos separados, pensando
em manutenção e em publicar no GitHub:

```
ps2_toolkit/
├── main.py          # interface gráfica
├── ul_format.py       # conversão ISO -> ul.cfg/USBExtreme
├── cover_art.py         # download de capas
├── usb_detect.py          # detecção de pen drive
├── opl_updater.py          # instalação/atualização do OPL
├── README.md, LICENSE, requirements.txt, .gitignore
```

Funcionalidades adicionadas nessa fase:

- **Download automático de capas**, usando o acervo público
  [xlenore/ps2-covers](https://github.com/xlenore/ps2-covers).
- **Detecção automática de pen drive** (por polling, sem dependências
  extras): ao conectar um pen drive novo, o app verifica se ele já tem
  OPL instalado e sugere atualizar, ou oferece instalar do zero — tudo
  opcional, com uma chave liga/desliga na interface.
- **Instalação/atualização do OPL** direto do repositório oficial
  (`ps2homebrew/Open-PS2-Loader`), preservando pastas de configuração
  existentes (`CFG`, `LNG`, `ART`, `THM`, `CHT`) pra não perder
  personalizações do usuário.

## Migração pro Claude Code + interface nova

Com o projeto rodando, o desenvolvimento migrou pro **Claude Code**
(direto no Visual Studio), o que permitiu iterar bem mais rápido —
inclusive com o próprio Code testando visualmente as mudanças (rodando
o app de verdade e tirando print da janela renderizada, não só lendo
código).

Principais mudanças dessa fase:

- Migração de `tkinter` puro pra **customtkinter**, com tema escuro
  inspirado na identidade visual do PS2/OPL (azul-marinho + ciano).
- Layout com **sidebar lateral** (ícones + texto) no lugar das abas
  antigas.
- Componentes de feedback visual: barra de progresso estilizada,
  indicador de status (idle/em andamento/sucesso/erro), log colorido
  por tipo de mensagem.
- Créditos no README: projeto idealizado por Sid, implementado em
  parceria com Claude/Claude Code.

## Funcionalidades pensando em quem não entende de tecnologia

Depois vieram melhorias pensando num usuário final leigo, não só em
quem já manja de homebrew:

- **Listagem de jogos já convertidos**: o app agora lê o `ul.cfg`
  existente numa pasta e mostra quais jogos já estão ali, em vez de só
  saber criar registros novos.
- **Busca de capa por nome do jogo**, em vez de exigir que a pessoa saiba
  o Game ID de cor. Usamos uma base de dados pública
  ([niemasd/GameDB-PS2](https://github.com/niemasd/GameDB-PS2)) que
  mapeia nome → serial, mostrando todas as edições regionais disponíveis
  (americana, europeia, japonesa etc.) pra escolher a capa certa mesmo
  quando o ISO específico não tem capa catalogada sob o próprio ID.
- Planejamento de empacotamento em **`.exe` standalone** via
  PyInstaller, pra qualquer pessoa poder instalar sem precisar ter
  Python ou usar terminal.

## Bug da capa: causa raiz e correção

Na primeira versão da busca de capa por nome apareceram dois problemas:
a lista de jogos não mostrava se um jogo já tinha capa baixada, e o
popup de busca não tinha um jeito de confirmar/salvar a capa encontrada
— parecia até estar faltando o botão.

Investigando a fundo, a causa raiz dos dois problemas era uma só: o
popup de busca tinha altura fixa, e quando a busca retornava muitos
resultados (23 no caso de "god of war"), o conteúdo excedia o tamanho
da janela. O Tkinter, sem ter de onde tirar espaço, espremia o último
elemento — o botão de confirmar — até sobrar 4 pixels de altura. Não
faltava botão nenhum: ele só estava achatado a ponto de virar uma
"barrinha azul" quase invisível.

Correção: o botão de confirmar passou a ficar fixo no rodapé da janela,
fora da área que rola, sempre com sua altura normal. A lista de jogos
também passou a mostrar uma miniatura real da capa (quando ela já
existe em `ART/<GAME_ID>_COV.jpg`) ou um indicador "sem capa" — pra
ficar claro de cara quais jogos ainda precisam de capa.

## Estrutura de pastas do OPL e renomear jogos

Duas funcionalidades pensadas em deixar o app mais parecido com um
gerenciador completo, tipo o OPL Manager:

- **Configurar Pasta OPL**: cria automaticamente as 9 pastas que o OPL
  espera (`CD`, `DVD`, `VMC`, `CFG`, `ART`, `THM`, `LNG`, `CHT`, `APPS`
  — lista confirmada direto no README oficial do projeto OPL antes de
  implementar), sem mexer no que já existe. Reaproveitado também na
  aba de conversão: se a pasta escolhida ainda não tem a estrutura
  completa, o app pergunta antes de criar.
- **Renomear jogo já convertido**: o detalhe técnico importante aqui é
  que o nome dos arquivos `ul.*` é baseado num CRC32 calculado a partir
  do nome de exibição — então renomear não é só trocar texto no
  `ul.cfg`, é recalcular o CRC, renomear fisicamente todos os arquivos
  no disco, e só então atualizar o registro. A implementação segue essa
  ordem estrita e desfaz qualquer renome já feito se algo falhar no
  meio do processo, pra nunca deixar um jogo com arquivos e `ul.cfg`
  dessincronizados.

## Redesign, doação, ajuda e busca de ID por nome

Com o funcional resolvido, veio uma leva de melhorias voltadas pra
experiência de quem vai usar o app:

- **Busca de Game ID por nome**: mesmo mecanismo já usado na busca de
  capa, agora reaproveitado pra preencher o campo de Game ID sem
  precisar saber o serial de cor.
- **Correção de um bug de formato**: quando o ID vinha da busca por
  nome (formato `SLUS-21134`, com traço), a conversão falhava porque o
  motor interno esperava o formato original do jogo (`SLUS_211.34`,
  com underscore e ponto). Criada uma função de normalização que aceita
  os dois formatos em qualquer ponto de entrada.
- **Redesign visual**, usando Playnite e o Steam Big Picture Mode como
  referência: fontes bem maiores, mais contraste em textos secundários,
  botões e campos mais altos, mais espaçamento — mantendo a paleta
  azul-marinho + ciano já estabelecida.
- **Botão de doação**: em dourado, destacado na sidebar, abrindo um
  link de pagamento pra quem quiser apoiar o projeto.
- **Painel de Ajuda**: guia simples pra quem nunca usou nada parecido —
  o que o app faz, passo a passo básico, o que fazer se a capa não for
  encontrada, e o que fazer se o jogo não aparecer no OPL depois de
  convertido.

## A race condition escondida atrás do "bug visual"

Um bug reportado como "visual" (a lista bagunçava ao rolar depois de
converter um jogo, mas se resolvia sozinha) acabou sendo bem mais sério
do que parecia. Reproduzindo de propósito — pausando a thread de
conversão bem no meio da atualização da lista — apareceu um
`TclError: invalid command name`: um widget sendo destruído por uma
thread de trabalho enquanto a thread principal do Tkinter ainda tentava
redesenhar ele. Uma condição de corrida de verdade, que em tese podia
até derrubar o app, não só bagunçar a tela.

A causa raiz era estrutural: as três páginas do app (Converter, Capas,
Instalar/Atualizar OPL) atualizavam widgets diretamente de dentro das
threads usadas pra conversão/download — e o Tkinter não é thread-safe.
A correção passou todas essas atualizações a rodar exclusivamente na
thread principal, testada com rolagem agressiva durante várias
conversões seguidas sem nenhum erro.

## Excluir jogo já convertido

Completando o ciclo de gerenciamento da lista de jogos: botão vermelho
de lixeira em cada item, com popup de confirmação antes de agir. A
exclusão apaga os arquivos `ul.*` físicos do pen drive (liberando o
espaço de verdade, não só removendo da lista), a capa associada, e só
então remove o registro do `ul.cfg` — na mesma ordem seguida no
renomear, pra nunca sobrar um estado inconsistente se algo falhar no
meio.

## Próximos passos

- Empacotar como `.exe` standalone via PyInstaller, pra qualquer pessoa
  instalar sem precisar de Python ou terminal.
- Subir o projeto pro GitHub como primeira versão pública.

---

*Este devlog documenta o desenvolvimento do PS2 Toolkit, uma alternativa
open-source ao USBUtil, feita em parceria entre Sid (ideia e condução do
projeto) e Claude/Claude Code (implementação).*