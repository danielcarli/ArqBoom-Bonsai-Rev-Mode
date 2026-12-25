# ArqBoom Bonsai Rev Mode

*[English](README.md) · [Español](README.es.md)*

Complemento para o [Blender](https://www.blender.org/) com o [Bonsai](https://bonsaibim.org/). Ele cria uma aba de trabalho com a organização que arquitetos já conhecem de outros programas BIM: faixa de botões no alto, propriedades e navegador de projeto à esquerda, plantas com fundo claro e paredes cortadas em cinza escuro.

![Uma planta no Modo Rev](docs/planta.png)

Quem desenha e edita continua sendo o Bonsai. O projeto é o mesmo arquivo IFC, com ou sem o Modo Rev.

## Instalar

Você precisa do Blender 5.1 ou mais novo, com o Bonsai instalado.

**Com atualizações pelo Blender:**

1. Em **Edit > Preferences > Get Extensions > Repositories**, clique em **+ > Add Remote Repository**.
2. Cole o endereço abaixo e marque **Check for Updates on Startup**.
3. Procure "ArqBoom" e clique em **Install**.

```
https://raw.githubusercontent.com/danielcarli/ArqBoom-Extensions/main/index.json
```

**Pelo arquivo:**

1. Baixe o arquivo [`arqboom_rev_mode-1.5.0.zip`](dist/arqboom_rev_mode-1.5.0.zip) (botão **Download raw file**). Não descompacte.
2. Arraste o zip para dentro da janela do Blender e confirme.

Desinstale essa cópia antes de passar para o endereço acima, porque duas cópias entram em conflito.

## Usar

1. Abra o projeto em **File > Open IFC Project**.
2. No alto da vista 3D, clique em **Modo Rev**.
3. No navegador, à esquerda, clique em uma planta, um andar em 3D, uma elevação ou um ambiente.
4. Use os botões da faixa. O rodapé da janela diz o que clicar em cada passo, e **Esc** termina.

Para voltar ao Blender de sempre, clique em **Sair do Modo Rev**. O idioma (português, espanhol ou inglês) fica no botão ao lado.

O triângulo na ponta direita da faixa esconde os botões e deixa só a linha das abas, para telas pequenas. O mesmo triângulo, ou um clique em uma aba, traz os botões de volta.

### Suas próprias plantas

![Um andar com duas plantas próprias](docs/plans.png)

As plantas do navegador são formas de olhar o modelo. **Duplicar planta**, nas propriedades, cria uma planta sua a partir do andar aberto, e ela aparece embaixo desse andar. Cada planta tem o próprio nome, escala, cotas, textos e categorias visíveis: o mesmo andar pode ter uma planta de layout e outra de pisos. **Nova planta de forro** cria uma que olha para cima.

Clique com o botão direito em uma planta sua, um corte ou uma elevação no navegador para **Duplicar**, **Duplicar com detalhamento** (leva junto as cotas e os textos), **Renomear** ou **Apagar**. São desenhos do Bonsai, guardados no arquivo IFC.

### Famílias

![As cadeiras de uma casa, selecionadas na lista de famílias](docs/families.png)

**Famílias**, no alto do navegador de projeto, lista todas as peças do projeto por categoria e tipo, com busca. Um clique seleciona todas as peças iguais na vista aberta. O **+** coloca mais uma.

O lápis, ou **Editar tipo** nas propriedades, abre o que todas as peças de um tipo têm em comum: o nome, as camadas de uma parede ou laje, ou a largura e a altura de uma porta ou janela feita no Bonsai. A janela diz quantas peças vão mudar e também pode criar um tipo novo. Peças sem tipo aparecem pelo nome e são mudadas uma a uma.

### Cópias, níveis, eixos e atalhos

![Eixos em uma planta e uma cadeira repetida pela Matriz](docs/modify.png)

A aba **Modificar** tem **Matriz**, que repete peças em distâncias iguais, **Espelhar**, **Paralela**, que cria uma parede ao lado de outra, **Dividir parede**, **Unir paredes** e **Anexar ao telhado**. As paredes copiadas levam junto as portas e janelas.

**Nível**, na aba **Arquitetura**, cria um andar com a própria planta. **Eixos** desenha as linhas com números e letras, que aparecem nas plantas.

Com o mouse sobre o desenho, digite duas letras, uma depois da outra, para começar um comando. Depois da primeira, o rodapé da janela mostra as opções.

| | |
|---|---|
| Construir | `WA` parede, `DR` porta, `WN` janela, `CL` pilar, `BM` viga, `SB` laje, `RF` telhado, `ST` escada, `RL` guarda-corpo, `CM` componente, `RM` ambiente, `LL` nível, `GR` eixos |
| Modificar | `MD` selecionar, `MV` mover, `CO` copiar, `RO` girar, `AR` matriz, `MM` espelhar, `DE` apagar, `TR` unir no canto, `EX` estender, `AL` alinhar, `OF` paralela, `SL` dividir parede, `AT` anexar ao telhado |
| Anotar | `DI` cota, `TX` texto, `TG` tag, `ME` medir |

Na aba do Modo Rev, eles ocupam o lugar das teclas de uma letra do Blender, como o `G` de mover. Para voltar a elas, desmarque **Atalhos de duas letras** na aba **Vista**.

### Tags e tabelas

![Tags em uma planta](docs/tags.png)

Abra uma das suas plantas e use **Tag em tudo**, na aba **Anotar**: cada ambiente recebe o nome e a área, e cada porta e janela, a marca e as medidas. **Tag** faz isso para uma peça de cada vez, com um clique. O tag mostra o que está no projeto, então muda junto com ele, e sai no desenho para imprimir.

Portas e janelas sem marca são numeradas nessa hora (`P1`, `J1`). As de mesmo tipo e tamanho têm a mesma marca. Mude a marca nas propriedades ou na tabela **Portas e janelas** da aba **Quantitativos**.

Nas tabelas, um clique em um tipo seleciona as peças dele. **Todas as peças** lista o projeto inteiro, com busca.

### Isométricas dos ambientes

![A vista isométrica de uma cozinha](docs/isometric.png)

Com o [ArqBoom Bonsai 3D Floor Viewer](https://github.com/danielcarli/ArqBoom-Bonsai-3D-Floor-Viewer) 1.2 ou mais novo também instalado, **Vistas 3D > Isométricas dos ambientes** lista os ambientes de cada andar. Um clique abre o ambiente na mesma aba, sem o forro e sem as duas paredes da frente. **Girar**, nas propriedades, mostra o ambiente do canto seguinte.

### Quantitativos

O botão no alto calcula áreas, volumes e medidas do projeto inteiro e guarda no IFC. Se algo mudar depois, ele fica vermelho e avisa que os números estão desatualizados. A aba **Quantitativos** mostra as tabelas de portas, janelas e ambientes e salva uma planilha.

A área de portas e janelas é a largura vezes a altura que estão no cadastro da peça. Peças sem essas medidas não entram, e a tabela diz quantas são.

## Limites

- **Espelhar** gira a cópia, não inverte a forma dela. Confira o lado em que as portas abrem.
- Portas e janelas que vieram de outro programa como forma fixa não mudam de tamanho.
- As tabelas abrem em uma janela e são salvas como planilha. Ainda não podem ser colocadas em um desenho.
- A cota pertence à planta, mas não acompanha uma parede que muda de lugar.
- Em projetos IFC2X3, o Bonsai não cria portas, janelas, pilares, vigas e telhados novos. O complemento avisa em vez de tentar.
- O cinza das paredes cortadas aparece só na tela, não nos desenhos para imprimir.
- Um arquivo com ambientes que fazem parte um do outro, em círculo, trava o próprio Bonsai ao abrir.
- Testado no Blender 5.3.1 com o Bonsai 0.9.0, em Linux.

## Licença

[GPL-3.0-or-later](LICENSE), a mesma do Bonsai. Este é um projeto independente, sem vínculo com o Bonsai, o IfcOpenShell, a Blender Foundation ou a Autodesk.
