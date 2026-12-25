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

1. Baixe o arquivo [`arqboom_rev_mode-1.0.0.zip`](dist/arqboom_rev_mode-1.0.0.zip) (botão **Download raw file**). Não descompacte.
2. Arraste o zip para dentro da janela do Blender e confirme.

Desinstale essa cópia antes de passar para o endereço acima, porque duas cópias entram em conflito.

## Usar

1. Abra o projeto em **File > Open IFC Project**.
2. No alto da vista 3D, clique em **Modo Rev**.
3. No navegador, à esquerda, clique em uma planta, um andar em 3D, uma elevação ou um ambiente.
4. Use os botões da faixa. O rodapé da janela diz o que clicar em cada passo, e **Esc** termina.

Para voltar ao Blender de sempre, clique em **Sair do Modo Rev**. O idioma (português, espanhol ou inglês) fica no botão ao lado.

### Quantitativos

O botão no alto calcula áreas, volumes e medidas do projeto inteiro e guarda no IFC. Se algo mudar depois, ele fica vermelho e avisa que os números estão desatualizados. A aba **Quantitativos** mostra as tabelas de portas, janelas e ambientes e salva uma planilha.

A área de portas e janelas é a largura vezes a altura que estão no cadastro da peça. Peças sem essas medidas não entram, e a tabela diz quantas são.

## Limites

- Ainda não há atalhos de duas letras.
- Em projetos IFC2X3, o Bonsai não cria portas, janelas, pilares, vigas e telhados novos. O complemento avisa em vez de tentar.
- O cinza das paredes cortadas aparece só na tela, não nos desenhos para imprimir.
- Um arquivo com ambientes que fazem parte um do outro, em círculo, trava o próprio Bonsai ao abrir.
- Testado no Blender 5.3.1 com o Bonsai 0.9.0, em Linux.

## Licença

[GPL-3.0-or-later](LICENSE), a mesma do Bonsai. Este é um projeto independente, sem vínculo com o Bonsai, o IfcOpenShell, a Blender Foundation ou a Autodesk.
