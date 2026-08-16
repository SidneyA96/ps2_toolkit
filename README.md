# PS2 Toolkit

*Desenvolvido com Claude Code · Idealizado por Sid*

Alternativa moderna e open-source ao **USBUtil**, para preparar jogos de
PlayStation 2 em pen drives FAT32 usando o [Open PS2 Loader (OPL)](https://github.com/ps2homebrew/Open-PS2-Loader).

Feito em Python, com interface gráfica em [`customtkinter`](https://github.com/TomSchimansky/CustomTkinter)
(tema escuro moderno inspirado na identidade visual do PS2/OPL), como
resposta à lentidão e à interface datada de ferramentas antigas da cena.

## Funcionalidades

- **Conversão de ISO > 4GB** para o formato `ul.cfg`/USBExtreme que o
  OPL lê em dispositivos FAT32 (sem precisar reformatar o pen drive).
- **Download automático de capas** (cover art) para a pasta `ART` do
  OPL, usando o acervo público [xlenore/ps2-covers](https://github.com/xlenore/ps2-covers).
- **Busca de capa por nome do jogo** (não precisa saber o serial de cor):
  digite "god of war" e escolha entre as edições/regiões encontradas
  (SLUS americano, SLES europeu, SLPS/SCAJ japonês etc.) — útil também
  quando o acervo só tem a capa catalogada sob o serial de outra região
  do mesmo jogo. Usa uma base local de mais de 13 mil títulos ([niemasd/GameDB-PS2](https://github.com/niemasd/GameDB-PS2)), sem depender de internet só pra buscar o nome.
- **Instalação/atualização do OPL** direto do repositório oficial,
  preservando configurações existentes (`CFG`, `LNG`, `ART`, `THM`, `CHT`...).
- **Configuração da estrutura de pastas do OPL** (`CD`, `DVD`, `VMC`,
  `CFG`, `ART`, `THM`, `LNG`, `CHT`, `APPS`) num clique, sem apagar nada
  que já exista — o app também oferece criar essa estrutura sozinho
  quando você aponta pra uma pasta de destino incompleta na conversão.
- **Renomear jogos já convertidos** direto na lista — o app recalcula o
  CRC32 do novo nome, renomeia os arquivos `ul.*` no disco e só depois
  atualiza o `ul.cfg`, sempre nessa ordem seguindo o processo com
  reversão em caso de falha, pra nunca deixar os arquivos e o registro
  dessincronizados.
- **Busca de Game ID por nome**: não sabe o serial do jogo? O campo
  Game ID da conversão tem um botão de busca que usa a mesma base de
  títulos da busca de capa e preenche o campo sozinho, já no formato
  certo.
- **Detecção automática de pen drive**: ao conectar um pen drive, o
  programa detecta se ele já tem o OPL instalado e sugere atualizar,
  ou oferece instalar do zero. Tudo opcional/configurável.

## Requisitos

- Python 3.10 ou superior
- Windows (a detecção de pen drive usa a API do Windows; as demais
  funções funcionam em qualquer sistema operacional)
- [`customtkinter`](https://pypi.org/project/customtkinter/) para a
  interface gráfica (`pip install -r requirements.txt`)
- Opcional: [`py7zr`](https://pypi.org/project/py7zr/) para extração
  automática do pacote `.7z` do OPL (`pip install py7zr`). Sem essa
  lib, o instalador baixa o `.7z` e pede pra você extrair manualmente
  com o [7-Zip](https://www.7-zip.org/).

## Instalação

```bash
git clone https://github.com/SidneyA96/ps2_toolkit.git
cd ps2_toolkit
pip install -r requirements.txt   # customtkinter (obrigatorio) + py7zr (opcional)
python main.py
```

## Uso

1. Abra o programa (`python main.py`).
2. Na página **Converter Jogo** (sidebar à esquerda), selecione o ISO
   e a pasta `OPL` do seu pen drive, dê um nome de exibição e clique
   em "Converter Jogo".
3. Na página **Capas**, baixe a arte de um jogo específico avulso. Se
   não souber o serial, use "Buscar capa por nome...", digite o nome do
   jogo, escolha a edição/região na lista e confirme a prévia.
4. Na página **Instalar/Atualizar OPL**, aponte pra raiz do pen drive
   e instale a build mais recente.
5. Deixe o interruptor "Detectar pen drive automaticamente" (no rodapé
   da sidebar) ligado pra receber um aviso sempre que conectar um pen
   drive novo.

## Aviso importante

O formato `ul.cfg`/USBExtreme foi mapeado por engenharia reversa pela
comunidade de homebrew do PS2 — não existe uma especificação oficial
publicada pela Sony ou pelos mantenedores do OPL. Este projeto segue a
documentação pública mais confiável disponível, mas **recomendamos
testar com um jogo pequeno antes de converter uma coleção inteira**.
Se um jogo não aparecer no OPL depois de convertido, o caminho mais
simples e garantido é formatar o pen drive em NTFS/exFAT e copiar o
ISO original sem dividir (o OPL moderno lê ambos os sistemas de
arquivos sem limite de 4GB).

## Gerando o instalável (.exe)

Esta seção é só pra quem for **distribuir** o programa (gerar um `.exe`
pra outras pessoas baixarem prontinho). Quem só quer **usar** o
programa não precisa disso — basta baixar o `.exe` já gerado, sem
instalar Python nem rodar `pip install` nenhum.

Pra gerar o `.exe` você (que está empacotando) precisa do Python e das
dependências de build instaladas:

```bash
pip install -r requirements.txt   # inclui o pyinstaller
pyinstaller build.spec
```

O resultado é um único arquivo standalone em `dist/PS2Toolkit.exe`
(sem janela de console por trás, com ícone próprio, e com a base de
títulos/ícone já embutidos — não precisa dos outros arquivos do
projeto junto). É esse único arquivo que você distribui; quem recebe
só precisa dar dois cliques nele.

> **Nota sobre antivírus:** executáveis gerados pelo PyInstaller às
> vezes são sinalizados por antivírus (principalmente Windows
> Defender/SmartScreen) como suspeitos ou "vírus desconhecido" na
> primeira execução. Isso é um **falso positivo conhecido** da
> ferramenta — decorre da forma como o PyInstaller empacota o Python
> num único executável autoextraível, um padrão que também é usado por
> malware, então heurísticas de antivírus reagem a ele mesmo quando o
> conteúdo é legítimo. Não é um indício de que o `.exe` deste projeto
> contenha vírus. Se isso acontecer, adicione uma exceção no antivírus
> ou, se preferir verificar por conta própria, gere o `.exe` você
> mesmo a partir do código-fonte com o comando acima.

## Estrutura do projeto

```
ps2_toolkit/
├── main.py           # interface grafica (customtkinter), une todos os modulos
├── ul_format.py       # conversao ISO -> ul.cfg/USBExtreme
├── cover_art.py        # download de capas
├── game_lookup.py       # busca de jogos por nome (base local)
├── usb_detect.py         # deteccao de pen drives (Windows)
├── opl_updater.py        # download/instalacao do OPL
├── opl_setup.py           # cria a estrutura de pastas que o OPL espera
├── resources.py            # resolve caminhos de dados (fonte vs .exe empacotado)
├── data/
│   └── ps2_titles.json    # base serial -> titulo (niemasd/GameDB-PS2)
├── assets/
│   └── icon.ico            # icone do app/.exe
├── build.spec              # receita do PyInstaller (gera o .exe)
├── requirements.txt
└── README.md
```

## Apoie o projeto

Se o PS2 Toolkit foi útil pra você, considere fazer uma doação (o app
também tem um botão "💛 Fazer uma doação" na sidebar): https://mpago.la/1yFZF3w

## Autoria

Projeto idealizado por **Sid** ([@SidneyA96](https://github.com/SidneyA96)) —
teve a ideia, definiu as funcionalidades e conduziu o desenvolvimento.
Implementação feita em parceria com **Claude** (Anthropic), como
assistente de programação.

Instagram: https://www.instagram.com/sid45788/

## Créditos

- [Open PS2 Loader](https://github.com/ps2homebrew/Open-PS2-Loader) — o loader homebrew que este projeto complementa.
- [xlenore/ps2-covers](https://github.com/xlenore/ps2-covers) — acervo de capas usado pela função de download.
- [niemasd/GameDB-PS2](https://github.com/niemasd/GameDB-PS2) — base de dados serial ↔ título usada na busca de capa por nome.
- USBUtil / USBExtreme — referência histórica do formato de divisão de arquivos.

## Licença

MIT — veja [LICENSE](LICENSE).
