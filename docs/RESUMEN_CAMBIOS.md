# Resumen de cambios: Mutante 2.0.0

Este documento explica qué se agregó en la versión 2, cómo se hizo, cómo probarlo y dónde están los límites.

## 1. Qué se implementó

Las nueve funciones de la petición, con su misma numeración, y las dos mejoras finales de la interfaz (A y B).

| N.º | Función | En una línea |
|---|---|---|
| 1 | Ejecutar sobre la carpeta actual | `mutante` sin argumento analiza la carpeta actual; `pyproject.toml` permite `pip install -e .` y deja el comando global `mutante`. |
| 2 | Métodos de clase y funciones anidadas | Métodos, constructores, estáticos y de clase se prueban construyendo el objeto; las anidadas, a través de la función que las contiene. |
| 3 | Tipos nuevos | `dict`, `tuple`, `None` y `Optional` (también `T \| None`). Las clases como parámetro se marcan "no soportada". |
| 4 | Pruebas de estado de objetos | La prueba generada comprueba los atributos del objeto después de la llamada. |
| 5 | Oráculo por especificaciones | El usuario escribe las respuestas correctas en `mutante_specs.py` y la prueba usa esas respuestas, no la salida actual. |
| 6 | Mapa de calor | El código de cada función con los puntos de mutación pintados según su resultado. |
| 7 | Reporte HTML | `reporte.html` autocontenido, con la tecla `r` en la interfaz y la opción `--reporte` en la línea de comandos. |
| 8 | Familias nuevas de mutantes | `sentencia`, `indice` y `argumentos`. |
| 9 | Clasificación de huecos | Cada mutante que sobrevive es "sin cobertura" o "sin assert". |
| A | Diff a color | El detalle de un mutante se muestra como un diff estilo git. |
| B | Panel de especificaciones | Panel `[5]` con cada especificación y los mutantes que mata. |

## 2. Cómo se hizo y qué archivos se tocaron

| Función | Archivos | Por qué |
|---|---|---|
| 1 | `mutante/__main__.py`, `pyproject.toml` | La carpeta pasa a ser opcional (por defecto `Path.cwd()`, sin subir a carpetas padre) y el paquete se instala con pip con el script `mutante`. |
| 2 | `mutante/modelo.py`, `mutante/analisis.py`, `mutante/corredor.py`, `mutante/ejecutor.py`, `mutante/generador.py` | `Funcion` ahora tiene `tipo`, `clase`, `constructor` y `no_soportada`, y el nombre pasa a ser cualificado (`Cuenta.depositar`, `resumen.suma`). El análisis detecta cada tipo con el árbol ANTLR. El corredor construye el objeto y llama el método. El generador escribe la plantilla de prueba que corresponde. |
| 3 | `mutante/candidatos.py` | Se parsea la anotación de forma recursiva y se arman valores candidatos para cada tipo. Una anotación sin parámetros (`dict` a secas) da un mensaje que pide indicar el tipo de los elementos. |
| 4 | `mutante/corredor.py`, `mutante/generador.py`, `mutante/modelo.py` | El corredor devuelve el estado del objeto. El generador lo compara con `assert` y también usa el estado para decidir si un mutante se distingue. |
| 5 | `mutante/analisis.py`, `mutante/oraculo.py`, `mutante/generador.py`, `mutante/motor.py`, `ejemplos/banco/mutante_specs.py` | ANTLR lee `mutante_specs.py`; el oráculo compara lo esperado con lo observado; el generador y el motor lo conectan con las pruebas y los mutantes. |
| 6 | `mutante/modelo.py`, `mutante/tui.py`, `mutante/reporte.py` | Las ayudas `puntos`, `calor` y `fin_de` dan la posición y el color de cada punto. La interfaz y el reporte usan la misma lógica. |
| 7 | `mutante/reporte.py`, `mutante/tui.py`, `mutante/__main__.py` | Reporte HTML con CSS en línea y sin recursos externos. |
| 8 | `mutante/analisis.py`, `mutante/modelo.py` | El Listener agrega los puntos de las tres familias, con el mismo corte por posiciones de token. |
| 9 | `mutante/cobertura_pytest.py`, `mutante/ejecutor.py`, `mutante/motor.py` | Un plugin de pytest mide qué líneas se ejecutan y el motor etiqueta cada sobreviviente. |
| A y B | `mutante/tui.py`, `tests/motor_falso.py` | Diff con colores, panel `[5]`, teclas `5` y `r`. |
| Ejemplo | `ejemplos/banco/` | Proyecto con clases, un anidado, tuplas, diccionarios y una especificación incumplida a propósito. |
| Pruebas | `tests/test_analisis.py`, `tests/test_candidatos.py`, `tests/test_ejecutor.py`, `tests/test_oraculo.py`, `tests/test_generador.py`, `tests/test_motor.py`, `tests/test_reporte.py`, `tests/test_tui.py`, `tests/test_sin_interfaz.py` | Cada función nueva tiene sus pruebas. |
| Documentación | `README.txt`, `README.md`, `docs/RESUMEN_CAMBIOS.md` | Manual actualizado. |

Los textos de salida de los ejemplos (`ejemplos/<x>/salida.txt`) y las pruebas generadas (`ejemplos/<x>/tests/test_mutante_<x>.py`) se regeneraron con la versión 2. Los cuatro ejemplos se corrieron con el comando `python -m mutante --sin-interfaz` dentro de cada carpeta, de modo que ningún archivo entregado contiene rutas absolutas.

Dos correcciones finales:

- Una anotación `list`, `tuple` o `dict` sin parámetros ya no dice "es una clase u objeto". Ahora dice que falta indicar el tipo de los elementos (por ejemplo `list[int]` o `dict[str, int]`).
- La cabecera del reporte muestra solo el nombre de la carpeta y la fecha, no la ruta absoluta. Con `--reporte`, el mensaje "Reporte escrito" imprime la ruta tal como la dio el usuario.

## 3. Cómo probarlo

Desde la raíz del proyecto de la herramienta:

```bash
.venv/bin/pip install -e .
mutante --help

.venv/bin/python -m pytest -q -p no:cacheprovider

cd ejemplos/banco
mutante --sin-interfaz
mutante --reporte
mutante --reporte informe.html
mutante                      # sin argumento: analiza la carpeta actual

mutante ejemplos/banco       # interfaz: teclas 1 a 5, r, f, c
```

Qué mirar en cada función:

- **Métodos, anidadas y estado**: abrir `ejemplos/banco/tests/test_mutante_banco.py` y buscar `test_Cuenta_depositar` (construye el objeto y compara el estado) y `banco.resumen.suma` en "Funciones no soportadas" de `salida.txt`.
- **Tipos**: `cobrar_cuotas` (tupla), `saldo_total` (diccionario) y `ultimo` (`float | None`).
- **Familias nuevas**: en la lista de mutantes de la interfaz (panel `[2]`) o en la tabla por familia del reporte.
- **Mapa de calor**: panel `[1]`, detalle de una función, o la sección "Mapa de calor" del reporte.
- **Huecos**: etiquetas `sin cubrir` y `sin assert` en el panel `[2]`; la línea "Sobreviven N: X sin cobertura, Y sin assert" en el resumen de `[1]`.
- **Especificaciones**: panel `[5]`; en `salida.txt` la sección "Especificaciones".
- **Diff**: panel `[2]`, detalle de un mutante.

## 4. Resultados

### Pruebas de la herramienta

`.venv/bin/python -m pytest -q -p no:cacheprovider`: **136 pruebas pasan en 241 s (4 min 1 s)**.

### Ejemplos

| Ejemplo | Mutantes | Antes | Después | Pruebas nuevas | Alertas |
|---|---|---|---|---|---|
| notas  | 22 | 50 % (11/22) | 95 % (21/22)  | 8  | 1 |
| tienda | 46 | 41 % (19/46) | 100 % (46/46) | 12 | 0 |
| texto  | 29 | 66 % (19/29) | 79 % (23/29)  | 6  | 1 |
| banco  | 97 | 10 % (10/97) | 85 % (82/97)  | 17 | 1 |

En `banco`, la alerta es `NoCumpleEspecificacion`: `cobrar_cuotas(100.0, 12)` devuelve `(124.0, 24.0)` y la especificación pide `(136.0, 36.0)`. El código usa `cuotas > 12` y la regla dice que desde 12 cuotas la tasa es 3 %. La herramienta lo encuentra sin que ninguna prueba del proyecto lo cubra.

`notas` sigue con los mismos 22 mutantes. `tienda` (de 42 a 46) y `texto` (de 25 a 29) suben respecto de la versión 1 porque las familias nuevas encontraron más puntos de mutación.

## 5. Qué es ANTLR y qué es el oráculo

- **ANTLR** (`mutante/analisis.py`) lee y entiende el código fuente y el archivo de especificaciones, sin ejecutarlos. Lo hacen el Listener `PuntosDeMutacion`, el Visitor `DatosDeFuncion` y el Visitor `LlamadasSpec`.
- **El oráculo** (`mutante/oraculo.py`) solo compara valores esperados con valores observados: dice si una especificación se cumple y si un mutante la rompe.
- Ninguno usa un LLM ni servicios externos.

## 6. Decisiones de diseño y sus límites

- **`xfail` estricto para especificaciones incumplidas.** La prueba falla hoy, queda marcada como fallo esperado y, si algún día el código la cumple, pytest avisa. Límite: la suite sigue en verde aunque haya un error conocido; hay que mirar la alerta.
- **Sin pruebas de caracterización cuando una especificación falla.** No se congela un comportamiento que ya se sabe que está mal. Límite: esa función queda con menos pruebas generadas hasta que se corrija el código o la especificación, y sus mutantes no se marcan como posibles equivalentes.
- **Funciones anidadas probadas a través de la contenedora.** No se pueden llamar desde afuera. Límite: si las entradas de la contenedora no llegan a la anidada, sus mutantes sobreviven. En `banco`, los de `resumen.suma` quedan como posibles equivalentes.
- **Intercambio de argumentos con chequeo de tipo solo entre literales.** Si los dos argumentos son literales de distinto tipo, no se genera el mutante. Con variables no se puede saber el tipo sin ejecutar, así que se genera igual.
- **Cobertura con un plugin propio de pytest que usa `sys.settrace`.** No agrega dependencias (por ejemplo `coverage`). Límite: mide líneas, no ramas.
- **Especificaciones leídas con ANTLR, sin ejecutarlas.** El archivo solo admite literales. Límite: no se pueden usar variables, funciones ni expresiones dentro de una `spec`.
- **Estado de objetos limitado a literales.** Solo se comparan atributos que se pueden escribir como literal.
- **Clases con decoradores o con herencia y sin `__init__` propio.** Se marcan como no soportadas, salvo que una `spec` dé el `init` explícito.

## 7. Interfaz de eventos del Motor

No se cambió la interfaz de eventos del Motor: `al_evento` sigue emitiendo solo `log`, `progreso`, `listo` y `error`, con los mismos datos; solo se agregaron textos de log nuevos.

Esto se verificó con `git diff mutante/motor.py`: las únicas líneas nuevas que llaman a `al_evento` emiten `"log"` (especificaciones leídas, errores de especificación, huecos y especificaciones incumplidas). La llamada con `"progreso"` solo cambió porque ahora recibe el argumento `specs` en la línea siguiente.
