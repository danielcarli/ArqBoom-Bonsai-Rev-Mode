# ArqBoom Bonsai Rev Mode

*[English](README.md) · [Português](README.pt-BR.md)*

Complemento para [Blender](https://www.blender.org/) con [Bonsai](https://bonsaibim.org/). Añade una pestaña de trabajo con la organización que los arquitectos ya conocen de otros programas BIM: cinta de botones arriba, propiedades y navegador de proyectos a la izquierda, y plantas con fondo claro y muros cortados en gris oscuro.

![Una planta en 3D](docs/floor.png)

Bonsai sigue haciendo el dibujo y la edición. El proyecto es el mismo archivo IFC, con o sin el Modo Rev.

## Instalar

Necesita Blender 5.1 o posterior, con Bonsai instalado.

**Con actualizaciones desde Blender (recomendado):**

1. En **Edit > Preferences > Get Extensions > Repositories**, haga clic en **+ > Add Remote Repository**.
2. Pegue la dirección de abajo y marque **Check for Updates on Startup**.
3. Busque "ArqBoom" y haga clic en **Install**.

```
https://raw.githubusercontent.com/danielcarli/ArqBoom-Extensions/main/index.json
```

**Desde el archivo:** descargue [`arqboom_rev_mode-1.5.0.zip`](dist/arqboom_rev_mode-1.5.0.zip) (**Download raw file**), no lo descomprima y arrástrelo a la ventana de Blender. Desinstale esa copia antes de pasar a la dirección de arriba, porque dos copias entran en conflicto.

## Usar

1. Abra el proyecto en **File > Open IFC Project**.
2. Arriba de la vista 3D, haga clic en **Modo Rev**.
3. En el navegador, a la izquierda, haga clic en una planta, un piso en 3D, un alzado o un ambiente.
4. Use los botones de la cinta. La parte inferior de la ventana dice dónde hacer clic en cada paso, y **Esc** termina.

Para volver al Blender de siempre, haga clic en **Salir del Modo Rev**. El idioma (español, inglés o portugués) se elige en el botón de al lado.

El triángulo del extremo derecho de la cinta oculta los botones y deja solo la fila de pestañas, para pantallas pequeñas. El mismo triángulo, o un clic en una pestaña, los trae de vuelta.

### Sus propias plantas

![Un nivel con dos plantas propias](docs/plans.png)

Las plantas del navegador son formas de mirar el modelo. **Duplicar planta**, en las propiedades, crea una planta suya a partir del nivel abierto, y aparece debajo de ese nivel. Cada una tiene su propio nombre, escala, cotas, textos y categorías visibles: el mismo nivel puede tener una planta de mobiliario y otra de suelos. **Nueva planta de techo** crea una que mira hacia arriba.

Haga clic derecho en una planta suya, una sección o un alzado del navegador para **Duplicar**, **Duplicar con detalles** (lleva también las cotas y los textos), **Cambiar nombre** o **Borrar**. Son dibujos de Bonsai, guardados en el archivo IFC.

### Familias

![Las sillas de una casa, seleccionadas en la lista de familias](docs/families.png)

**Familias**, en la parte superior del navegador de proyecto, muestra todas las piezas del proyecto por categoría y tipo, con búsqueda. Un clic selecciona todas las piezas iguales en la vista abierta. El **+** coloca otra.

El lápiz, o **Editar tipo** en las propiedades, abre lo que todas las piezas de un tipo tienen en común: el nombre, las capas de un muro o losa, o el ancho y la altura de una puerta o ventana hecha en Bonsai. La ventana dice cuántas piezas van a cambiar y también puede crear un tipo nuevo. Las piezas sin tipo aparecen por su nombre y se cambian una a una.

### Copias, niveles, ejes y atajos

![Ejes en una planta y una silla repetida con Matriz](docs/modify.png)

La pestaña **Modificar** tiene **Matriz**, que repite piezas a distancias iguales, **Simetría**, **Desfase**, que crea un muro paralelo, **Dividir muro**, **Fusionar muros** y **Unir a la cubierta**. Los muros copiados llevan consigo sus puertas y ventanas.

**Nivel**, en la pestaña **Arquitectura**, crea un piso con su propia planta. **Ejes** dibuja las líneas con números y letras, que aparecen en las plantas.

Con el ratón sobre el dibujo, escriba dos letras, una después de la otra, para iniciar un comando. Después de la primera, la parte inferior de la ventana muestra las opciones.

| | |
|---|---|
| Construir | `WA` muro, `DR` puerta, `WN` ventana, `CL` pilar, `BM` viga, `SB` losa, `RF` cubierta, `ST` escalera, `RL` barandilla, `CM` componente, `RM` habitación, `LL` nivel, `GR` ejes |
| Modificar | `MD` seleccionar, `MV` mover, `CO` copiar, `RO` rotar, `AR` matriz, `MM` simetría, `DE` borrar, `TR` unir en esquina, `EX` extender, `AL` alinear, `OF` desfase, `SL` dividir muro, `AT` unir a la cubierta |
| Anotar | `DI` cota, `TX` texto, `TG` etiqueta, `ME` medir |

En la pestaña del Modo Rev ocupan el lugar de las teclas de una letra de Blender, como la `G` de mover. Para recuperarlas, desmarque **Atajos de dos letras** en la pestaña **Vista**.

### Etiquetas y tablas

![Etiquetas en una planta](docs/tags.png)

Abra una de sus plantas y use **Etiquetar todo**, en la pestaña **Anotar**: cada habitación recibe su nombre y su área, y cada puerta y ventana, su marca y sus medidas. **Etiqueta** lo hace para una pieza cada vez, con un clic. La etiqueta muestra lo que hay en el proyecto, así que cambia con él, y sale en el dibujo para imprimir.

Las puertas y ventanas sin marca se numeran en ese momento (`P1`, `V1`). Las del mismo tipo y tamaño comparten la marca. Cámbiela en las propiedades o en la tabla de puertas y ventanas de la pestaña **Cantidades**.

En las tablas, un clic en un tipo selecciona sus piezas. **Todas las piezas** muestra el proyecto entero, con búsqueda.

### Isométricas de las habitaciones

![La vista isométrica de una cocina](docs/isometric.png)

Con [ArqBoom Bonsai 3D Floor Viewer](https://github.com/danielcarli/ArqBoom-Bonsai-3D-Floor-Viewer) 1.2 o posterior también instalado, **Vistas 3D > Isométricas de las habitaciones** muestra las habitaciones de cada planta. Un clic abre la habitación en la misma pestaña, sin el techo ni las dos paredes de delante. **Girar**, en las propiedades, la muestra desde la esquina siguiente.

### Cantidades

El botón de arriba calcula áreas, volúmenes y medidas de todo el proyecto y los guarda en el IFC. Si algo cambia después, se pone rojo y avisa que los números están desactualizados. La pestaña **Cantidades** muestra las tablas de puertas, ventanas y ambientes y guarda una planilla.

El área de una puerta o ventana es su ancho por su altura nominales. Las piezas sin esas medidas quedan fuera, y la tabla dice cuántas son.

## Límites

- **Simetría** gira la copia, no invierte su forma. Compruebe hacia qué lado abren las puertas.
- Las puertas y ventanas que vinieron de otro programa como forma fija no cambian de tamaño.
- Las tablas se abren en una ventana y se guardan como planilla. Todavía no se pueden colocar en un dibujo.
- La cota pertenece a la planta, pero no acompaña a un muro que se mueve.
- En proyectos IFC2X3, Bonsai no puede crear puertas, ventanas, columnas, vigas ni cubiertas nuevas. El complemento avisa en vez de intentarlo.
- El gris de los muros cortados aparece solo en la pantalla, no en los planos para imprimir.
- Un archivo con ambientes que forman parte uno del otro, en círculo, bloquea el propio Bonsai al abrirlo.
- Probado en Blender 5.3.1 con Bonsai 0.9.0, en Linux.

## Pruebas

Con Bonsai y el complemento instalados:

```sh
blender -b --command extension build --source-dir arqboom_rev_mode --output-dir dist
python tests/check_strings.py            # every text has its translations
python tests/test_security.py            # imports, files, network, permissions, contents of the zip
# the next two need a Python with ifcopenshell and numpy
python tests/make_sample.py sample.ifc
python tests/make_hostile.py sample.ifc hostile.ifc
# scenarios: safety, hostile, unplug, drawing, drawings, families, modify, tags, performance
blender --enable-event-simulate -P tests/in_blender.py -- safety sample.ifc
```

## Licencia

[GPL-3.0-or-later](LICENSE), la misma de Bonsai. Proyecto independiente, sin relación con Bonsai, IfcOpenShell, la Blender Foundation ni Autodesk.
