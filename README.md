# vocaLab

PWA para ampliar vocabulario en inglés, español y alemán con repaso espaciado. Cada mazo es monolingüe y conserva sus acepciones y ejemplos.

Sin dependencias, cuentas ni servicios externos. Interfaz en español, tema claro u oscuro según el sistema y funcionamiento sin conexión después de descargar correctamente la app y sus tres mazos.

## Uso local

Desde la raíz del repositorio:

```sh
python3 -m http.server 8000
```

Abre `http://localhost:8000/`. Se necesita un servidor: abrir `index.html` mediante `file://` no permite cargar correctamente los datos ni registrar el service worker. En producción se requiere HTTPS; localhost sirve para desarrollo.

Selecciona EN, ES o DE y elige un ámbito: **Vocabulario culto**, **Elegante y refinado**, **Tecnología e informática**, **Negocios y gestión**, **Economía y finanzas**, **Derecho**, **Medicina general** o **Caballerosidad y etiqueta**. Solo aparecen los ámbitos con palabras. Cada uno muestra nuevas (sin respuestas), vencidas (fecha de repaso alcanzada) y aprendidas (con intervalo de al menos un día; también pueden estar vencidas). Una palabra puede aparecer en varios ámbitos y comparte el mismo progreso en todos.

El tamaño de sesión, **10, 20 o 30**, queda guardado. En cada ámbito se seleccionan primero las vencidas, de más antigua a más reciente, y después las nuevas en el orden del mazo, hasta el tamaño elegido. Se usan menos si no hay suficientes. **Repaso pendiente** incluye solo vencidas de todos los ámbitos del idioma. **Difíciles** incluye palabras con algún fallo o facilidad menor que 2,5, ordenadas por más fallos y menor facilidad, aunque todavía no estén vencidas. Ambos accesos muestran su conteo y se desactivan si están vacíos.

Durante la sesión, los controles están en una barra fija en la parte inferior: **Voltear** antes de ver el reverso y las cuatro calificaciones después, sin desplazarse aunque la tarjeta sea larga. Toca la tarjeta o pulsa **Voltear** para ver las acepciones; Espacio también voltea. Un botón enfocado conserva su acción normal con Espacio. Tras voltear, califica con **Otra vez / Difícil / Bien / Fácil** o las teclas **1–4**. Cada botón anticipa el siguiente intervalo. En alemán, el reverso de los sustantivos muestra además el artículo y el plural cuando la fuente los da sin ambigüedad. Antes de voltear no se puede calificar. **Anterior** y **Siguiente**, o las flechas izquierda y derecha, permiten consultar las respuestas anteriores y volver a la tarjeta pendiente, sin recalificarlas ni saltar la pendiente. El contador indica las restantes y las respuestas dadas. Al finalizar se muestra el total de cada calificación y se vuelve a los modos.

En **Practicar** se elige el sentido, que queda guardado. **Reconocer la palabra** (por defecto) muestra la palabra y pide recordar su significado. **Recordar la palabra** muestra las definiciones, la categoría y la primera letra; el reverso da la palabra con IPA, artículo y plural si los hay, y las acepciones con ejemplos. En el anverso, el lema, su plural alemán y las palabras que empiecen por ellos se sustituyen por `____`. No se ocultan otras formas de la misma raíz (`sovereign` en la definición de `sovereignty`, `führen` en la de `Führung`) ni el lema en mitad de un compuesto. Cada palabra tiene **un solo estado de repaso** para los dos sentidos: calificarla en uno cuenta en el otro. La exportación no cambia.

El repaso usa SM-2 simplificado: facilidad inicial 2,5 y mínima 1,3; los intervalos se redondean al día más cercano. **Otra vez** reduce la facilidad en 0,2, suma un fallo, reinicia las repeticiones, fija el repaso a diez minutos y reencola la carta al final de la sesión actual, sin esperar esos diez minutos. **Difícil** reduce la facilidad en 0,15 y multiplica el intervalo por 1,2 (mínimo un día). **Bien** da 1 día en la primera respuesta acertada, 3 en la segunda y después multiplica por la facilidad. **Fácil** da 4 días a una nueva y después multiplica por facilidad × 1,3; aumenta la facilidad en 0,15. Las respuestas distintas de Otra vez suman una repetición. Los intervalos de los botones se expresan en minutos, días, meses aproximados de 30 días o años.

En **Ajustes y progreso**, **Exportar progreso** descarga una copia JSON de los tres idiomas. **Importar progreso** acepta una copia válida de hasta 10 MB y fusiona por id, conservando la entrada con `last` más reciente (en empate conserva la actual). La importación inválida no cambia el progreso. **Reiniciar progreso** pide confirmación dentro de la página y borra el progreso de los tres idiomas en este dispositivo; no modifica idioma ni tamaño de sesión.

El progreso es **local por dispositivo y navegador**, sin sincronización ni cuenta. Vive en `localStorage`, clave `vocalab-progress-v1`, por id estable, con `ease`, `interval`, `reps`, `lapses`, `due` y `last` (fechas en milisegundos Unix). Los ids ausentes del mazo se conservan en las copias pero no intervienen en conteos ni sesiones. La app solicita almacenamiento persistente si el navegador lo permite; este puede denegarlo. Si el almacenamiento está bloqueado o lleno, se avisa y puedes seguir en memoria y exportar. Borrar los datos del navegador también puede borrar el progreso: guarda una copia para trasladarlo o recuperarlo.

## Regenerar los datos

El pipeline está en `tools/build_decks.py`. Consulta sus opciones y requisitos antes de regenerar:

```sh
python3 tools/build_decks.py --help
python3 tools/build_decks.py
```

La app espera `data/en.json`, `data/es.json` y `data/de.json`, un objeto con `lang`, `source`, `generatedAt` y `words`. Cada entrada debe tener un id y lema únicos, IPA (puede estar vacía), categoría y entre una y tres acepciones con ejemplos. El esquema v2 añade `version: 2`, conteos por ámbito en la cabecera y una lista `modes` por palabra, con los ids del contrato en `PLAN.md` §12. Los mazos v1 sin `modes` se tratan como Vocabulario culto.

Los sustantivos alemanes admiten además estos campos opcionales, extraídos de Wiktionary (nunca deducidos de la terminación):

- `article`: `der`, `die` o `das`; con varios géneros válidos, `der/das`, `der/die/das`, etc., en ese orden.
- `plural`: primera forma de nominativo plural sin variantes marcadas. Si la acepción indica «Plural »…«», se usa esa.
- `pluralOnly: true`: la palabra no tiene singular (`die Kosten`). Lleva `article: "die"` y `plural` igual al lema.

Cada campo debe valer para **todas** las acepciones mostradas: se omite si la fuente no lo da, si las entradas homógrafas de las que salen las acepciones no coinciden, si todas las acepciones son «sin plural» (solo el plural) o si el lema es un adjetivo sustantivado cuya forma con artículo definido difiere (`der Angestellte`, no `der Angestellter`). Las fuentes, cambios y licencias correspondientes se documentan en `data/ATTRIBUTION.md`. Los mazos deben estar presentes antes de publicar: el precache completo depende de los tres.

## Pruebas

Sin dependencias, desde la raíz del repositorio (Node 18 o posterior y Python 3.9 o posterior):

```sh
node --test
python3 -m unittest
```

## Publicar

Cuando el repositorio esté creado y la publicación autorizada, sube estos archivos y los datos a GitHub. En **Settings → Pages**, selecciona la rama de publicación y la carpeta raíz. No hace falta ejecutar un build. Las rutas relativas permiten alojarla bajo `/vocalab/`.

Abre la dirección que proporcione Pages y usa la opción del navegador **Añadir a pantalla de inicio** o **Instalar aplicación**, si está disponible. Espera el mensaje **Disponible sin conexión** antes de desconectarte. La caché se limita a los archivos de esta app.

Al publicar cambios, incrementa `VERSION` en `sw.js`. La instalación descarga el shell y los tres mazos; la activación retira únicamente cachés anteriores de esta app y este ámbito. La app responde desde la caché y la refresca en segundo plano: una publicación nueva se ve en la siguiente apertura con conexión.

## Licencias y autoría

Código e iconos originales: MIT, texto en `LICENSE`. Datos: Wiktionary en inglés, español y alemán, extraídos con Wiktextract (kaikki.org) y modificados, con licencia CC BY-SA; consulta `data/ATTRIBUTION.md` para las fuentes, versiones aplicables y atribuciones. La licencia MIT del código no sustituye la licencia de los datos.
