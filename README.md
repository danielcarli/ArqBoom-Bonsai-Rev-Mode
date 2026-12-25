# ArqBoom Bonsai Rev Mode

*[English](#english) · [Español](#español)*

Complemento para o [Blender](https://www.blender.org/) com o [Bonsai](https://bonsaibim.org/). Ele cria uma aba de trabalho com a organização que arquitetos já conhecem de outros programas BIM: faixa de botões no alto, propriedades e navegador de projeto à esquerda, plantas com fundo claro e paredes cortadas em cinza escuro.

![Uma planta no Modo Rev](docs/planta.png)

Quem desenha e edita continua sendo o Bonsai. O projeto é o mesmo arquivo IFC, com ou sem o Modo Rev.

## Instalar

Você precisa do Blender 5.1 ou mais novo, com o Bonsai instalado.

1. Baixe o arquivo [`arqboom_rev_mode-1.0.0.zip`](dist/arqboom_rev_mode-1.0.0.zip) (botão **Download raw file**). Não descompacte.
2. Arraste o zip para dentro da janela do Blender e confirme.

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

---

## English

Add-on for [Blender](https://www.blender.org/) with [Bonsai](https://bonsaibim.org/). It adds a tab laid out the way architects know from other BIM programs: a ribbon at the top, properties and a project browser on the left, and floor plans on white with the cut walls in dark grey. Drawing and editing are still done by Bonsai, on the same IFC file.

![A floor in 3D, with the quantities out of date](docs/floor.png)

**Install.** You need Blender 5.1 or later with Bonsai. Download [`arqboom_rev_mode-1.0.0.zip`](dist/arqboom_rev_mode-1.0.0.zip) (**Download raw file**), do not unzip it, and drag it into the Blender window.

**Use.** Open a project with **File > Open IFC Project** and click **Rev Mode** at the top of the 3D viewport. Pick a view in the project browser, and use the ribbon: the bottom of the window says what to click, and **Esc** ends a command. **Leave Rev Mode** goes back to the usual tabs. The interface is in English, Portuguese and Spanish.

**Quantities.** The button at the top measures the whole project and keeps the results in the IFC file. It turns red when something changes afterwards. The **Quantities** tab lists doors, windows and rooms and saves a spreadsheet. The area of a door or window is its nominal width times its height; those without a size are left out and counted apart.

**Limits.** No two-letter shortcuts yet. In IFC2X3 projects Bonsai cannot create doors, windows, columns, beams and roofs, so the add-on says so. The grey of the cut walls is only on the screen, not in printable drawings. A file with rooms that are part of each other hangs Bonsai itself. Tested on Blender 5.3.1 with Bonsai 0.9.0 on Linux.

**Tests.** With Bonsai and the add-on installed:

```sh
blender -b --command extension build --source-dir arqboom_rev_mode --output-dir dist
python tests/check_strings.py            # every text has its translations
python tests/test_security.py            # imports, files, network, permissions, contents of the zip
# the next two need a Python with ifcopenshell and numpy
python tests/make_sample.py sample.ifc
python tests/make_hostile.py sample.ifc hostile.ifc
# scenarios: safety, hostile, unplug, drawing, performance
blender --enable-event-simulate -P tests/in_blender.py -- safety sample.ifc
```

**Licence.** [GPL-3.0-or-later](LICENSE), the same as Bonsai. This is an independent project, not affiliated with Bonsai, IfcOpenShell, the Blender Foundation or Autodesk.

---

## Español

Complemento para [Blender](https://www.blender.org/) con [Bonsai](https://bonsaibim.org/). Añade una pestaña con cinta de botones, propiedades y navegador de proyecto, y plantas con fondo claro. Bonsai sigue haciendo el dibujo y la edición, en el mismo archivo IFC.

**Instalar.** Necesita Blender 5.1 o posterior con Bonsai. Descargue [`arqboom_rev_mode-1.0.0.zip`](dist/arqboom_rev_mode-1.0.0.zip) (**Download raw file**), no lo descomprima y arrástrelo a la ventana de Blender.

**Usar.** Abra un proyecto en **File > Open IFC Project** y haga clic en **Modo Rev**, arriba de la vista 3D. Elija una vista en el navegador y use la cinta: la parte inferior de la ventana dice qué hacer, y **Esc** termina. El botón de cantidades se pone rojo cuando algo cambia después del cálculo.

**Licencia.** [GPL-3.0-or-later](LICENSE). Proyecto independiente, sin relación con Bonsai, IfcOpenShell, la Blender Foundation ni Autodesk.
