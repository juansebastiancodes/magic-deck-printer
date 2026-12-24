# Magic Deck Printer

Prepará un mazo de Magic para imprimir a tamaño real. La aplicación corre en tu computadora y usa [Scryfall](https://scryfall.com/) para identificar las cartas y obtener sus imágenes. No necesita una cuenta de Moxfield.

## Aplicación de escritorio para Windows

Abrí **Magic Deck Printer** desde el escritorio o con doble clic en `dist\Magic Deck Printer.exe`. Se abre en su propia ventana y se cierra junto con el servidor local. Usa el runtime Microsoft Edge WebView2. En la pantalla de exportación, **Abrir PDF** usa el lector de Windows y **Abrir carpeta** muestra los archivos generados.

Si descargaste el código fuente, podés generar el ejecutable y el acceso directo desde PowerShell con Python 3.10 o posterior. Cerrá la aplicación antes de volver a compilarla.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop.txt
.\.venv\Scripts\python.exe build_desktop.py
.\CrearAccesoDirecto.ps1
```

El ejecutable contiene la interfaz, la configuración inicial y los dorsos incluidos. Se puede copiar solo a otra carpeta. Dentro de `dist` usa los recursos y la carpeta `results` del proyecto. Al usarlo por separado los busca en `%LOCALAPPDATA%\Magic Deck Printer`.

## Mis mazos

- Pulsá **Guardar** o **Ctrl+S** después de cargar la lista. Elegí un nombre para conservar cada edición, su idioma, las cantidades, los tokens seleccionados, la opción de imprimir solo tokens y los ajustes de impresión.
- La barra superior mantiene a la vista el total de copias del mazo y las fichas opcionales por separado. El contador del editor se actualiza al escribir, sin consultar Scryfall. La vista previa indica cuánto se va a imprimir.
- **Mis mazos** permite buscar, abrir, eliminar o empezar un mazo nuevo. Al iniciar una sesión nueva se abre el último mazo guardado. Un punto en **Guardar** indica cambios pendientes. Si editás el texto, cargá la lista otra vez antes de guardar. Las cartas que conservan el mismo nombre, edición y número mantienen su impresión al cambiar cantidades o moverlas. Revisá los tokens si quitaste una carta que los generaba.
- Usá **Guardar copia** para probar variantes sin modificar el original. Si otra ventana guardó una versión más reciente, podés conservar tu trabajo como copia.
- En Windows la biblioteca se guarda en `%LOCALAPPDATA%\Magic Deck Printer\decks.sqlite3` y se comparte entre la versión web y la de escritorio. Para hacer una copia de seguridad cerrá ambas y copiá el archivo. Las imágenes de `resources/deck` se guardan por referencia. Conservá esos archivos con sus nombres originales.
- El mazo guardado se puede abrir sin volver a consultar Moxfield. Para reimprimir sin conexión, exportá primero las caras necesarias con conexión y conservá `resources/cache`, que guarda imágenes y datos de edición. Para buscar otras ediciones y descubrir tokens necesitás conexión.

## Versión web en Windows

1. Instalá Python 3.10 o posterior si todavía no lo tenés.
2. Abrí `Iniciar.cmd` con doble clic. Prepara las dependencias en `.venv` y abre [Magic Deck Printer](http://127.0.0.1:5177/).
3. Dejá abierta la consola mientras usás la aplicación. Para detenerla, pulsá Ctrl+C en esa ventana.

También podés iniciar el servidor manualmente desde la carpeta del proyecto. En una terminal con tu entorno de Python activo, ejecutá

```sh
python -m pip install -r requirements.txt
python app.py --open
```

Si el puerto está ocupado, usá `python app.py --port 5178 --open`. El servidor escucha únicamente en la interfaz local. No hace falta compilar JavaScript.

## De la lista al PDF

1. Pegá el enlace de un mazo de Moxfield o una lista de cartas sobre el ejemplo. **Importar** permite abrir un archivo de texto, leer `card-list.txt` o ver las imágenes que ya estén en `resources/deck/`.
2. Elegí el idioma preferido y pulsá **Cargar lista** o Ctrl+Enter. Las líneas sin cantidad cuentan como una copia. Se incluyen todas las secciones que pegues, también comandante y banquillo. El límite web es de 1000 cartas.
3. Revisá la edición, el número y el idioma bajo cada imagen. Pulsá la imagen o las flechas para comparar otras impresiones. Podés filtrar las ediciones cargadas por set, año o número y cambiar el idioma en la galería. La flecha circular muestra la cara posterior cuando existe. Para repartir las copias entre dos artes, ingresá dos líneas.
4. Al elegir una imagen se actualiza la línea en el editor. Para sumar o quitar copias usá el contador o la vista de lista. Si editás el texto a mano, volvé a cargarlo. Las líneas que no se pudieron resolver bloquean la salida para evitar un PDF incompleto. **Buscar sin edición** permite corregir un set inexistente conservando el nombre.
5. Revisá **Ajustes** y pulsá **Generar PDF**. En **PDF listo**, pulsá **Imprimir** para ver el documento en el diálogo de impresión. Elegí la impresora, el mismo papel que seleccionaste en la app y la escala **100 % o tamaño real**. Confirmá el trabajo en ese diálogo.
6. Si elegiste PDF separados, usá **Imprimir frentes** e **Imprimir dorsos** por separado. También podés imprimir la hoja de calibración. Si tu navegador bloquea la impresión de documentos incrustados, usá **Abrir PDF**.
7. **Imágenes** arma un ZIP con los archivos originales y los dorsos propios, sin modificar el contenido de `resources/deck/`.

### Importación de Moxfield y selección de tokens

Pegá un enlace como `https://moxfield.com/decks/ID` en el editor y pulsá **Importar de Moxfield**. También podés ir a **Importar → Enlace de Moxfield**. El programa consulta el mazo sin iniciar sesión. Si Moxfield restringe el acceso, exportá el texto del mazo y pegalo en el editor.

Marcá las secciones que querés imprimir. Por defecto se incluyen el mazo principal, los comandantes, los compañeros y los hechizos distintivos disponibles. El banquillo y las demás secciones son opcionales. Se conservan las cantidades, los códigos de edición y los números de colección.

- Dejá marcado **Elegir tokens al cargar el mazo** para revisar las fichas y los emblemas al importar. Si lo desmarcás, podés abrir **Tokens** más tarde. Este botón también funciona con listas de texto.
- Elegí cada ficha por imagen y ajustá la cantidad. Las flechas junto a la edición permiten cambiar el arte. Podés usar **Uno de cada** y después ajustar las copias. El contador indica cuántas hojas y lugares libres quedan.
- Las fichas opcionales se agregan al final del trabajo sin cambiar el texto original. Las que ya están en el texto cuentan como cartas de esa lista. Para sacar un PDF aparte, marcá **Imprimir solo tokens**. Usá **Incluir mazo** para volver a imprimir el conjunto.
- Las sugerencias combinan la información disponible en Moxfield y las relaciones directas de Scryfall. Pueden faltar fichas. Podés agregarlas por nombre, edición y número en el editor.

### Ejemplos de texto admitidos

```text
Commander
1 Atraxa, Praetors' Voice (C16) 28 *F*

Deck
2 Lightning Bolt (STA) 42
1x Sol Ring
1 Beast Within (PLST) BBD-190
1 Delver of Secrets // Insectile Aberration (ISD) 51
3 Island
Beast [tfdn]
1 [M11#146] Lightning Bolt
```

Se leen listas de texto de Moxfield, Arena, MTGO y variantes con corchetes, cantidades con `x`, comentarios y marcas de acabado. La selección usa set y número cuando están presentes. Si no hay edición, busca por nombre. Las coincidencias aproximadas y los cambios de idioma se señalan para revisión. Los acabados foil no alteran el PDF. Para los archivos usá texto plano. Los CSV no son compatibles.

## Impresión y calibración

- Cada mazo nuevo usa A4, solo frentes, margen de 5 mm, separación de 0 mm, bordes negros de 1,5 mm y guías en los márgenes. Entran 9 cartas de 63,5 × 88,9 mm por hoja. **Restablecer** recupera estos valores en Ajustes. Los mazos guardados mantienen su propia configuración.
- En **Ajustes** podés recorrer la vista previa hoja por hoja, ampliar los detalles y ver el frente y el dorso. Comparte la geometría del PDF y usa miniaturas. El grosor de las marcas se realza en pantalla.
- Para juntar las cartas pulsá **Sin separación**. Las **Guías de corte en los márgenes** dejan 1 mm libre antes de la carta y se dibujan solo alrededor del conjunto. A separación cero, cada borde compartido tiene una única marca por lado. Si no hay espacio físico para una marca o cruz, se acorta o se omite.
- **Bordes negros** rellena las esquinas y cubre el contorno del frente y del dorso. Desactivá la opción para conservar los bordes originales. El ancho inicial es 1,5 mm. Usá **0 mm** para rellenar solo las esquinas. El borde se dibuja hacia adentro, hasta 3,5 mm, sin reescalar la carta. Revisá los diseños sin marco antes de imprimir. El dorso blanco, las imágenes originales y el ZIP se mantienen intactos.
- En `config.yml` las opciones correspondientes son `black-borders`, `border-mm`, `GAP_MM` y `guided-lines`. Con `fronts-only: true` la salida inicial y el script de consola imprimen solo los frentes. Para imprimir también los dorsos desde consola usá `fronts-only: false`.
- Imprimí al **100 % o tamaño real**, sin ajustar al papel. En doble faz usá giro por el borde largo. Los dorsos tienen columnas en espejo para coincidir con el frente.
- Podés generar un PDF intercalado, dos PDF separados o solo los frentes. El dorso en blanco sustituye únicamente al dorso genérico. Las cartas de dos caras conservan el suyo si imprimís ambas caras.
- Usá **Hoja de calibración** para imprimir dos páginas de cruces y mirar la hoja a contraluz. En **Ajustes** los valores positivos mueven el dorso a la derecha y hacia arriba. La rotación positiva es antihoraria. La ampliación suma milímetros al ancho y alto. En hojas con varias cartas se limita la ampliación del dorso a la separación disponible para evitar superposiciones.
- Los valores iniciales salen de `config.yml`. `DEFAULT_BACK` apunta al dorso predeterminado y la alternativa está en `resources/alternative-back-images/back.jpg`. Las medidas físicas en el PDF se calculan en milímetros, independientemente del campo histórico `DPI`.

## Archivos y conexión

Al abrirse por primera vez se consulta un mazo público de ejemplo. Para resolver una lista, la aplicación envía nombres o identificadores de edición a Scryfall. Las vistas previas vienen de su servidor de imágenes. Los archivos de alta resolución se descargan al exportar y se reutilizan desde `resources/cache/`. Si es necesario, podés vaciar esa caché con la app cerrada. Una limitación temporal de Scryfall requiere esperar antes de reintentar.

La pestaña recuerda la lista y las elecciones durante la sesión. El navegador recuerda el idioma. Los ajustes de impresión se guardan con cada mazo. La interfaz no cambia `card-list.txt` ni `config.yml`. Los PDF y ZIP se guardan en `results/` con fecha y hora. Para imprimir imágenes locales podés usar **Importar → Ver resources/deck** sin consultar ediciones. Si agregaste imágenes después de abrir el navegador, recargá la página.

## Scripts de consola

Los scripts siguen disponibles y usan rutas relativas a la carpeta del proyecto.

| Comando | Función |
| --- | --- |
| `python fetch_images.py` | Lee `card-list.txt` y descarga el mazo en `resources/deck/`. |
| `python count_deck.py` | Cuenta las copias imprimibles sin contar dorsos como cartas. |
| `python generate_pdf.py` | Imprime todas las imágenes de esa carpeta según `config.yml`. |
| `python generate_calibration_page.py` | Genera un PDF con cruces de calibración. |

Se admiten JPG, JPEG y PNG. Por ejemplo, `3 Forest.png` representa tres copias. Para una carta de dos caras usá `2 F01 Día.png` y `B01 Noche.png`. La descarga por consola actualiza únicamente las imágenes propias que reconoce por su manifiesto y que no se editaron. Las imágenes manuales o de versiones anteriores también se incluyen al imprimir esa carpeta.

## Pruebas sin conexión

```sh
python -m pip install pytest
python -m pytest -q
```

Para probar los cambios de edición y cantidad en JavaScript, ejecutá `node --test tests/test_reconcile.js` con Node.js 18 o posterior.
