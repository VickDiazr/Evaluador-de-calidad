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

---

## Uso

Con interfaz de terminal (recomendado para la demo):

```bash
.venv/bin/python -m mutante <carpeta del proyecto>
```

Sin interfaz (imprime avisos y un resumen en texto plano):

```bash
.venv/bin/python -m mutante <carpeta del proyecto> --sin-interfaz
```

> En Windows, usar `.venv\Scripts\python` en lugar de `.venv/bin/python`.

### Ejemplos listos para probar

El repositorio trae tres proyectos de ejemplo en `ejemplos/`:

```bash
# Con interfaz
.venv/bin/python -m mutante ejemplos/notas

# Sin interfaz (ideal para ver el resumen de una)
.venv/bin/python -m mutante ejemplos/notas  --sin-interfaz
.venv/bin/python -m mutante ejemplos/tienda --sin-interfaz
.venv/bin/python -m mutante ejemplos/texto  --sin-interfaz
```

### Opciones de línea de comandos

| Opción | Descripción |
|---|---|
| `--sin-interfaz` | Corre el ciclo completo sin abrir la TUI. Sale con código `0`, o `1` si hubo un error. |
| `--hilos N` | Cantidad de mutantes que se prueban en paralelo. |
| `--tiempo S` | Segundos máximos por corrida de `pytest` (timeout por mutante). |

### Teclas de la interfaz

| Tecla | Acción |
|---|---|
| `m` | Medir (antes; después, si ya hay pruebas generadas) |
| `g` | Generar pruebas en los valores frontera |
| `c` | **Ciclo completo**: medir → generar → volver a medir |
| `f` | Filtro de mutantes: Todos / Sobreviven / Cambiaron |
| `tab` / `shift+tab` | Siguiente / anterior panel |
| `1`–`4` | Ir al panel de funciones, mutantes, pruebas o alertas |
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
| tienda | 42 | 38 % (16/42) | 100 % (42/42) | 12 | 0 |
| texto  | 25 | 64 % (16/25) | 80 % (20/25)  | 6  | 1 |

Alertas detectadas: `notas.promedio([])` lanza `ZeroDivisionError` y `texto.primero([])` lanza `IndexError` (posibles errores del programa).

---

## ¿Cómo usa ANTLR?

- La **gramática de Python 3** (de [grammars-v4](https://github.com/antlr/grammars-v4)) está en `gramatica/`.
- El patrón **Listener** (`PuntosDeMutacion`) recorre el árbol sintáctico para encontrar los puntos de mutación (operadores relacionales, aritméticos, lógicos, constantes, `return`, asignaciones compuestas).
- El patrón **Visitor** (`DatosDeFuncion`) extrae los parámetros, tipos, condiciones y excepciones propias de cada función.
- Los mutantes se arman **cortando el texto original con las posiciones de los tokens** (`token.start` y `token.stop`). El lexer descarta espacios y comentarios, así que reconstruir el código desde los tokens los perdería.

---

## Qué soporta y sus límites

- Solo **funciones de nivel superior** (no métodos de clase ni funciones anidadas).
- Parámetros de tipo `int`, `float`, `bool`, `str` y listas de esos tipos.
- El operador `:=` (*walrus*) no está soportado por esta versión de la gramática.
- Las pruebas generadas **guardan la salida ACTUAL del código**. Si el código tiene un error, la prueba lo da por bueno: hay que revisar que las salidas sean correctas. Cuando una entrada lanza una excepción que la función no lanza a propósito, se muestra como **alerta**.
- *"Posible equivalente"* quiere decir que ninguna entrada candidata distinguió al mutante del original. **No** quiere decir que se haya demostrado que sean equivalentes.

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
pytest.ini                   configuración de pytest de la herramienta
gramatica/                   gramática ANTLR de Python 3 (.g4) y apoyo
mutante/__main__.py          línea de comandos y modo sin interfaz
mutante/modelo.py            clases de datos y cálculo del puntaje
mutante/analisis.py          recorre el árbol ANTLR: funciones y mutantes (Listener + Visitor)
mutante/candidatos.py        elige las entradas candidatas por función
mutante/ejecutor.py          copias temporales, corre pytest y prueba mutantes
mutante/corredor.py          ejecuta una función con entradas dadas y mide líneas
mutante/generador.py         crea el archivo test_mutante_<módulo>.py
mutante/motor.py             une todo: analizar, medir, generar y ciclo
mutante/tui.py               interfaz de terminal (Textual)
mutante/parser/              parser y lexer generados por ANTLR
tests/                       pruebas de la propia herramienta
ejemplos/notas, tienda, texto   proyectos de ejemplo con sus pruebas
```

---

## Pruebas de la herramienta

```bash
.venv/bin/python -m pytest
```

(En Windows: `.venv\Scripts\python -m pytest`.)
