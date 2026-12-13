# Mutante

**Herramienta de pruebas de mutación (*mutation testing*) y generación automática de pruebas para Python, construida con ANTLR v4.**

Proyecto Final — Lenguajes de Programación, Universidad Nacional de Colombia.

---

## ¿Qué es?

`mutante` mide **qué tan buenas son las pruebas (tests) de un programa Python**. Un conjunto de pruebas puede tener 100 % de cobertura de líneas y aun así no detectar errores reales. Las pruebas de mutación responden la pregunta que la cobertura no responde: *si rompo el código, ¿mis pruebas se dan cuenta?*

La idea:

1. Se **daña el programa a propósito**. Cada versión dañada es un **mutante** (por ejemplo, cambiar `>` por `>=`, o `+` por `-`).
2. Se corren las pruebas `pytest` del proyecto contra cada mutante.
   - Si las pruebas **fallan** con el mutante → el mutante fue **detectado** (bien, las pruebas sirven).
   - Si las pruebas **siguen pasando** con el código roto → el mutante **sobrevive** (hay un hueco en las pruebas).
3. El **puntaje de mutación** = porcentaje de mutantes detectados. Es la métrica de calidad.

Además, la herramienta **genera automáticamente las pruebas que faltan** en los valores frontera de las condiciones de cada función, y vuelve a medir para mostrar cuánto mejoró el puntaje.

Todo se maneja desde una **interfaz de terminal** (TUI hecha con Textual) o en modo **sin interfaz** para scripts.

---

## Requisitos

- **Python 3.10 o superior.**
- **No hace falta Java** para *usar* la herramienta: el parser de ANTLR ya viene generado en `mutante/parser/`. Java solo se necesita para regenerar el parser si se cambia la gramática.

---

## Instalación

**Linux y macOS:**

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

**Windows:**

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Para tener el comando global `mutante`, instala también el paquete en modo editable (en Windows, con `.venv\Scripts\pip`):

```bash
.venv/bin/pip install -e .
```

Sin este paso se puede usar `python -m mutante` desde la raíz del proyecto de la herramienta.

---

## Uso

Con el comando instalado, **sin argumento analiza la carpeta actual** (no busca en carpetas padre):

```bash
cd mi_proyecto
mutante
```

Con interfaz de terminal (recomendado para la demo):

```bash
mutante <carpeta del proyecto>
.venv/bin/python -m mutante <carpeta del proyecto>   # sin instalar el comando
```

Sin interfaz (imprime avisos y un resumen en texto plano):

```bash
mutante <carpeta del proyecto> --sin-interfaz
```

Con reporte HTML (implica el modo sin interfaz):

```bash
mutante <carpeta del proyecto> --reporte                 # escribe <carpeta>/reporte.html
mutante <carpeta del proyecto> --reporte informe.html    # en la ruta que indiques
```

> En Windows, usar `.venv\Scripts\python` en lugar de `.venv/bin/python`.

### Ejemplos listos para probar

El repositorio trae cuatro proyectos de ejemplo en `ejemplos/`:

```bash
# Con interfaz
.venv/bin/python -m mutante ejemplos/notas

# Sin interfaz (ideal para ver el resumen de una)
.venv/bin/python -m mutante ejemplos/notas  --sin-interfaz
.venv/bin/python -m mutante ejemplos/tienda --sin-interfaz
.venv/bin/python -m mutante ejemplos/texto  --sin-interfaz

# Con clases, especificaciones y reporte HTML
.venv/bin/python -m mutante ejemplos/banco  --sin-interfaz --reporte
```

### Opciones de línea de comandos

| Opción | Descripción |
|---|---|
| `--sin-interfaz` | Corre el ciclo completo sin abrir la TUI. Sale con código `0`, o `1` si hubo un error. |
| `--hilos N` | Cantidad de mutantes que se prueban en paralelo. |
| `--tiempo S` | Segundos máximos por corrida de `pytest` (timeout por mutante). |
| `--reporte [RUTA]` | Corre el ciclo completo sin interfaz, imprime el resumen y escribe un reporte HTML. Sin `RUTA` lo escribe en `<carpeta>/reporte.html`. Imprime `Reporte escrito: <ruta>`. |

### Teclas de la interfaz

| Tecla | Acción |
|---|---|
| `m` | Medir (antes; después, si ya hay pruebas generadas) |
| `g` | Generar pruebas en los valores frontera |
| `c` | **Ciclo completo**: medir → generar → volver a medir |
| `f` | Filtro de mutantes: Todos / Sobreviven / Cambiaron |
| `tab` / `shift+tab` | Siguiente / anterior panel |
| `1`–`5` | Ir al panel de funciones, mutantes, pruebas, alertas o especificaciones |
| `r` | Escribir el reporte HTML en `<proyecto>/reporte.html` |
| `0` | Ir al detalle |
| `j` / `k` (o flechas) | Bajar / subir |
| `?` | Abrir o cerrar la ayuda |
| `q` | Salir |

---

## El ciclo completo

Al pulsar `c` (o al correr con `--sin-interfaz`), la herramienta:

1. **Analiza** el proyecto con ANTLR y crea los mutantes.
2. **Mide (antes)**: corre las pruebas propias del proyecto contra cada mutante, ignorando los archivos `test_mutante_*.py` de corridas anteriores.
3. **Genera** `tests/test_mutante_<módulo>.py` dentro del proyecto analizado, con casos en los valores frontera.
4. **Mide (después)**: vuelve a medir incluyendo las pruebas nuevas.

> La herramienta solo escribe y borra archivos `test_mutante_*.py`. **El código y las pruebas del proyecto no se tocan**: los mutantes se prueban siempre en copias temporales.

---

## Resultados de los ejemplos

Salida de `python -m mutante ejemplos/<x> --sin-interfaz` (texto completo en `ejemplos/<x>/salida.txt`):

| Ejemplo | Mutantes | Antes | Después | Pruebas nuevas | Alertas |
|---|---|---|---|---|---|
| notas  | 22 | 50 % (11/22) | 95 % (21/22)  | 8  | 1 |
| tienda | 46 | 41 % (19/46) | 100 % (46/46) | 12 | 0 |
| texto  | 29 | 66 % (19/29) | 79 % (23/29)  | 6  | 1 |
| banco  | 97 | 10 % (10/97) | 85 % (82/97)  | 17 | 1 |

Alertas detectadas: `notas.promedio([])` lanza `ZeroDivisionError`, `texto.primero([])` lanza `IndexError` (posibles errores del programa) y, en `banco`, `cobrar_cuotas(100.0, 12)` no cumple su especificación (`NoCumpleEspecificacion`).

`ejemplos/banco` también trae `reporte.html`, el reporte generado con `--reporte`.

---

## ¿Cómo usa ANTLR?

- La **gramática de Python 3** (de [grammars-v4](https://github.com/antlr/grammars-v4)) está en `gramatica/`.
- El patrón **Listener** (`PuntosDeMutacion`) recorre el árbol sintáctico para encontrar los puntos de mutación (operadores relacionales, aritméticos, lógicos, constantes, `return`, asignaciones compuestas).
- El patrón **Visitor** (`DatosDeFuncion`) extrae los parámetros, tipos, condiciones y excepciones propias de cada función.
- Otro **Visitor** (`LlamadasSpec`) lee las llamadas `spec(...)` del archivo `mutante_specs.py`.
- Los mutantes se arman **cortando el texto original con las posiciones de los tokens** (`token.start` y `token.stop`). El lexer descarta espacios y comentarios, así que reconstruir el código desde los tokens los perdería.

---

## Qué es ANTLR y qué es el oráculo

- **ANTLR** (`mutante/analisis.py`) **lee y entiende** el código fuente y el archivo de especificaciones, **sin ejecutarlos**. Lo hace con el Listener `PuntosDeMutacion`, el Visitor `DatosDeFuncion` y el Visitor `LlamadasSpec`.
- El **oráculo** (`mutante/oraculo.py`) **solo compara** valores esperados con valores observados: decide si una especificación se cumple y si un mutante la rompe.
- Ninguno de los dos usa un LLM ni servicios externos.

---

## Qué soporta y sus límites

### Qué funciones se prueban

- Funciones de **nivel superior**.
- **Métodos de instancia**: se construye el objeto con valores candidatos para los parámetros de `__init__` y después se llama el método. Si la clase no define `__init__`, se construye sin argumentos.
- **Constructores** (`__init__`): se prueba el estado del objeto construido.
- **Métodos estáticos** (`@staticmethod`) y **de clase** (`@classmethod`): se llaman como `Clase.metodo(...)`.
- **Funciones anidadas**: no se pueden llamar desde afuera. Sus mutantes se prueban con las entradas de la función que las contiene. En la lista aparecen como *no soportada: función anidada*, pero sus mutantes cuentan en el puntaje.
- Las **clases anidadas** no se detectan: sus puntos de mutación quedan en la función detectada que las contiene.

### Cuándo se marca "no soportada"

No se generan pruebas para la función, aunque sus mutantes se siguen midiendo con las pruebas del proyecto. Pasa cuando:

- es un método o constructor de una clase con decoradores (por ejemplo `@dataclass`);
- es un método de una clase que hereda de algo distinto de `object` y no define su propio `__init__`;
- es un método de instancia o de clase que no recibe `self` ni `cls`;
- usa `*args` o `**kwargs`;
- tiene un parámetro con un tipo no soportado (por ejemplo una clase propia como `Producto`) o sin tipo deducible.

### Tipos de parámetro soportados

- `int`, `float`, `bool`, `str` y `None`.
- `list[T]`, `tuple[T1, ..., Tn]`, `tuple[T, ...]` y `dict[K, V]`, con tipos soportados adentro (también anidados).
- `Optional[T]`, `T | None` y `None | T`.
- Los alias `List`, `Tuple`, `Dict` y `Optional` de `typing`.

Una anotación sin parámetros (`list`, `tuple` o `dict` a secas) no se soporta: hay que indicar el tipo de los elementos, por ejemplo `list[int]` o `dict[str, int]`. Sin anotación, el tipo se deduce del valor por defecto o de las condiciones de la función.

### Pruebas de estado de objetos

En métodos y constructores, además del valor devuelto, la prueba generada comprueba el **estado del objeto** (sus atributos) después de la llamada. Solo se comparan los atributos cuyo valor se puede escribir como literal.

### Otros límites

- El operador `:=` (*walrus*) no está soportado por esta versión de la gramática.
- **Sin especificaciones**, las pruebas generadas **guardan la salida ACTUAL del código**. Si el código tiene un error, la prueba lo da por bueno: hay que revisar que las salidas sean correctas. **Con una especificación** (ver más abajo) esta limitación queda resuelta para esa función: la prueba usa el valor que tú escribiste, no el que devuelve el código. Cuando una entrada lanza una excepción que la función no lanza a propósito, se muestra como **alerta**.
- *"Posible equivalente"* quiere decir que ninguna entrada candidata distinguió al mutante del original. **No** quiere decir que se haya demostrado que sean equivalentes.
- El intercambio de argumentos solo comprueba el tipo cuando los dos son literales. Con variables, se prueba el mutante y las pruebas dirán si lo detectan.

---

## Familias de mutantes

| Familia | Qué cambia |
|---|---|
| `relacional` | un comparador por otro (`<` por `<=` o `>=`, `==` por `!=`, ...) |
| `aritmetico` | un operador aritmético (`+` por `-`, `*` por `/`, ...) |
| `logico` | `and` por `or` y al revés, y quita `not` |
| `constante` | números, textos y booleanos por otros valores |
| `retorno` | el valor de un `return` |
| `asignacion` | `+=` por `-=`, `*=` por `/=` y sus inversos |
| `sentencia` | una asignación o una expresión por `pass` |
| `indice` | un índice `x[i]` por `x[i + 1]` o `x[i - 1]` |
| `argumentos` | intercambia dos argumentos consecutivos de una llamada |

---

## Mapa de calor

En la interfaz, el detalle de una función (`[1]`) muestra su código con cada punto de mutación pintado: **rojo** si el mutante sobrevive, **verde** si lo detectan las pruebas y **amarillo** si es un posible equivalente. Debajo hay una leyenda. El reporte HTML trae el mismo mapa para cada función, con un *tooltip* que lista `#id original → reemplazo: estado`. Las funciones anidadas se ven dentro del código de la función que las contiene.

---

## Clasificación de huecos

A cada mutante que sobrevive se le dice por qué:

- **sin cobertura**: ninguna prueba ejecuta la línea del mutante. Hace falta una prueba que llegue hasta ahí.
- **sin assert**: la línea sí se ejecuta, pero ningún `assert` distingue el resultado. Hace falta un `assert` más fuerte.

La cobertura se mide corriendo la suite sobre el código original con un plugin propio de pytest (`mutante/cobertura_pytest.py`) que usa `sys.settrace`. Se mide dos veces: antes (sin las pruebas generadas) y después (con ellas). En la interfaz aparece como etiqueta `sin cubrir` o `sin assert` en la lista de mutantes, y en el resumen como `Sobreviven N: X sin cobertura, Y sin assert`.

---

## Panel de especificaciones

El panel `[5]` lista las especificaciones de `mutante_specs.py`, con `✓` si el código las cumple, `✗` si no y `!` si la especificación tiene un error. Cada fila muestra `funcion(args) → esperado`. El detalle trae la especificación completa, lo que obtuvo el código, el error si lo hay y los mutantes que mata. Se filtra por la función elegida en `[1]`. Sin `mutante_specs.py` explica cómo escribir una.

---

## Oráculo por especificaciones (`mutante_specs.py`)

Un **oráculo** es lo que dice cuál es la respuesta correcta. Por defecto la herramienta usa como oráculo la salida actual del código. Si pones un archivo `mutante_specs.py` en la raíz del proyecto, **tú defines las respuestas correctas**.

Formato (una llamada por línea, solo con literales):

```python
spec("modulo.funcion", [args], esperado, init=[...], estado={...})
```

- `"modulo.funcion"`: módulo y función. Para métodos, `"modulo.Clase.metodo"`.
- `[args]`: argumentos de la llamada, en una lista o tupla.
- `esperado`: el valor que debe devolver (cualquier literal).
- `init=[...]` (opcional): argumentos del constructor, para métodos.
- `estado={...}` (opcional): atributos que debe tener el objeto después de la llamada.
- Los argumentos que falten se completan con los valores por defecto de la función, si son literales.

Ejemplo (`ejemplos/banco/mutante_specs.py`):

```python
spec("banco.cobrar_cuotas", [100.0, 6], (112.0, 12.0))
spec("banco.Cuenta.es_vip", [], True, init=["ana", 1000.0])
spec("banco.Cuenta.depositar", [50.0], 150.0, init=["ana", 100.0], estado={"titular": "ana", "saldo": 150.0, "movimientos": 1})
```

El archivo no se analiza como código del proyecto ni se ejecuta: la herramienta lo lee con ANTLR.

Qué pasa con cada especificación:

- **Si el código la cumple**: se genera una prueba normal con el valor esperado, y esa prueba también **mata mutantes**. El resumen dice cuántos mata cada especificación.
- **Si el código NO la cumple**: sale una alerta `NoCumpleEspecificacion` con lo esperado y lo obtenido, y la prueba se escribe como **`xfail` estricto** (pytest la cuenta como fallo esperado y avisa si algún día pasa). Para esa función **no se generan pruebas de caracterización**: no se congela un comportamiento que ya se sabe que está mal.
- **Si la especificación tiene un error** (función que no existe, argumento que no es literal, argumentos de más o de menos): se muestra con `!` y no se usa.

Con `spec`, la limitación de "grabar la salida actual" **queda resuelta para esa función**. Para las funciones sin `spec` todo sigue igual: las pruebas guardan la salida actual.

---

## Regenerar el parser

Solo hace falta si se cambia la gramática. **Esto sí necesita Java.**

```bash
pip install antlr4-tools
cd gramatica/
python transformGrammar.py
antlr4 -v 4.13.2 -Dlanguage=Python3 -visitor -listener -o ../mutante/parser Python3Lexer.g4 Python3Parser.g4
```

Luego copiar `Python3LexerBase.py` y `Python3ParserBase.py` a `mutante/parser/`, y en
`mutante/parser/Python3LexerBase.py` cambiar `from Python3Parser import Python3Parser`
por `from .Python3Parser import Python3Parser`.

---

## Estructura del proyecto

```
README.md / README.txt       este manual
requirements.txt             dependencias (antlr4 runtime, pytest, textual)
pyproject.toml               instalación con pip y comando "mutante"
pytest.ini                   configuración de pytest de la herramienta
gramatica/                   gramática ANTLR de Python 3 (.g4) y apoyo
mutante/__main__.py          línea de comandos y modo sin interfaz
mutante/modelo.py            clases de datos y cálculo del puntaje
mutante/analisis.py          recorre el árbol ANTLR: funciones, mutantes y especificaciones (Listener + Visitors)
mutante/candidatos.py        elige las entradas candidatas por función
mutante/ejecutor.py          copias temporales, corre pytest y prueba mutantes
mutante/corredor.py          ejecuta una función con entradas dadas y mide líneas
mutante/cobertura_pytest.py  plugin de pytest que mide la cobertura de líneas
mutante/oraculo.py           compara lo esperado con lo observado (specs)
mutante/generador.py         crea el archivo test_mutante_<módulo>.py
mutante/motor.py             une todo: analizar, medir, generar y ciclo
mutante/reporte.py           reporte HTML con el mapa de calor
mutante/tui.py               interfaz de terminal (Textual)
mutante/parser/              parser y lexer generados por ANTLR
tests/                       pruebas de la propia herramienta
docs/RESUMEN_CAMBIOS.md      resumen de los cambios de la versión 2
ejemplos/notas, tienda, texto, banco   proyectos de ejemplo con sus pruebas
ejemplos/banco/mutante_specs.py   especificaciones del ejemplo banco
```

---

## Pruebas de la herramienta

```bash
.venv/bin/python -m pytest
```

(En Windows: `.venv\Scripts\python -m pytest`.)
