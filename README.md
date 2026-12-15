# vocaLab

PWA sencilla para ampliar vocabulario en inglés, español y alemán. Cada mazo es monolingüe: eliges un idioma y repasas diez palabras aleatorias con sus acepciones y ejemplos. Si hay menos de diez, la sesión usa las disponibles.

Sin dependencias, cuentas ni servicios externos. Interfaz en español, tema claro u oscuro según el sistema y funcionamiento sin conexión después de descargar correctamente la app y sus tres mazos.

## Uso local

Desde la raíz del repositorio:

```sh
python3 -m http.server 8000
```

Abre `http://localhost:8000/`. Se necesita un servidor: abrir `index.html` mediante `file://` no permite cargar correctamente los datos ni registrar el service worker. En producción se requiere HTTPS; localhost sirve para desarrollo.

Selecciona EN, ES o DE y pulsa **Nueva sesión (10 palabras)**. Toca la tarjeta o pulsa **Voltear** para ver las acepciones. Espacio también voltea; las flechas izquierda y derecha navegan. Un botón enfocado conserva su acción normal con Espacio. Tras la última palabra, **Siguiente** lleva al final de sesión. **Repetir** conserva las mismas palabras y su orden; **Nueva sesión** vuelve a sortear. Solo se guarda el último idioma en el almacenamiento local, si está disponible.

## Regenerar los datos

El pipeline está en `tools/build_decks.py`. Consulta sus opciones y requisitos antes de regenerar:

```sh
python3 tools/build_decks.py --help
python3 tools/build_decks.py
```

La app espera `data/en.json`, `data/es.json` y `data/de.json`, un objeto con `lang`, `source`, `generatedAt` y `words`. Cada entrada debe tener un lema único, IPA (puede estar vacía), categoría y entre una y tres acepciones con ejemplos. Las fuentes, cambios y licencias correspondientes se documentan en `data/ATTRIBUTION.md`. Los mazos deben estar presentes antes de publicar: el precache completo depende de los tres.

## Publicar

Cuando el repositorio esté creado y la publicación autorizada, sube estos archivos y los datos a GitHub. En **Settings → Pages**, selecciona la rama de publicación y la carpeta raíz. No hace falta ejecutar un build. Las rutas relativas permiten alojarla bajo `/vocalab/`.

Abre la dirección que proporcione Pages y usa la opción del navegador **Añadir a pantalla de inicio** o **Instalar aplicación**, si está disponible. Espera el mensaje **Disponible sin conexión** antes de desconectarte. La caché se limita a los archivos de esta app.

Al publicar cambios, incrementa `VERSION` en `sw.js`. La instalación descarga el shell y los tres mazos; la activación retira únicamente cachés anteriores de esta app y este ámbito. La app responde desde la caché y la refresca en segundo plano: una publicación nueva se ve en la siguiente apertura con conexión.

## Licencias y autoría

Código e iconos originales: MIT, texto en `LICENSE`. Datos: CC BY-SA; consulta `data/ATTRIBUTION.md` para las fuentes, versiones aplicables y atribuciones. La licencia MIT del código no sustituye la licencia de los datos.
