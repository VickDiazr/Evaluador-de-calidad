MUTANTE
=======

Qué es
------
Mutante mide qué tan buenas son las pruebas de un programa Python. Para eso
daña el programa a propósito (cada daño es un "mutante") y revisa si las
pruebas pytest del proyecto lo notan. Después genera las pruebas que faltan en
los valores frontera de las condiciones de cada función y vuelve a medir. Todo
se maneja desde una interfaz de terminal hecha con Textual, o sin interfaz.

Requisitos
----------
- Python 3.10 o superior.
- Para USAR la herramienta no hace falta Java: el parser ya viene generado en
  mutante/parser.

Instalación
-----------
Linux y macOS:
    python -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/pip install -e .

Windows:
    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt
    .venv\Scripts\pip install -e .

El último paso (pip install -e .) instala el comando global "mutante". Sin
instalarlo también se puede usar "python -m mutante" desde la raíz del
proyecto de la herramienta.

Uso
---
    mutante                          analiza la carpeta actual
    mutante <carpeta del proyecto>
    mutante <carpeta del proyecto> --sin-interfaz
    mutante <carpeta del proyecto> --reporte
    python -m mutante <carpeta del proyecto>      (sin instalar el comando)

Sin argumento, "mutante" analiza la carpeta actual. No busca en carpetas
padre.

Opciones:
    --sin-interfaz  corre el ciclo completo sin abrir la interfaz. Imprime los
                    avisos y un resumen en texto plano. Sale con código 0, o
                    con 1 si hubo un error.
    --reporte [RUTA]
                    corre el ciclo completo sin interfaz, imprime el resumen y
                    escribe un reporte HTML. Sin RUTA lo escribe en
                    <carpeta>/reporte.html. Imprime "Reporte escrito: <ruta>".
    --hilos N       cantidad de mutantes que se prueban en paralelo.
    --tiempo S      segundos máximos por corrida de pytest.

En Linux y macOS se usa .venv/bin/python; en Windows, .venv\Scripts\python.

Teclas de la interfaz
---------------------
    m          medir (antes; después si ya hay pruebas generadas)
    g          generar pruebas en los valores frontera
    c          ciclo completo: medir, generar y volver a medir
    f          filtro de mutantes: Todos, Sobreviven, Cambiaron
    tab        siguiente panel
    shift+tab  panel anterior
    1 a 5      ir al panel de funciones, mutantes, pruebas, alertas o
               especificaciones
    r          escribir el reporte HTML en <proyecto>/reporte.html
    0          ir al detalle
    j / k      bajar / subir (también las flechas)
    ?          abrir o cerrar la ayuda
    q          salir

El ciclo completo
-----------------
Al pulsar c (o con --sin-interfaz) la herramienta:
1. Analiza el proyecto y crea los mutantes.
2. Mide: corre las pruebas propias del proyecto contra cada mutante, sin contar
   los archivos test_mutante_*.py que haya de corridas anteriores.
3. Genera tests/test_mutante_<módulo>.py dentro del proyecto analizado.
4. Vuelve a medir con las pruebas nuevas incluidas.

La herramienta solo escribe y borra archivos test_mutante_*.py. El código y las
pruebas del proyecto no se tocan: los mutantes se prueban en copias temporales.

Qué soporta y sus límites
-------------------------
Funciones que se prueban:
- Funciones de nivel superior.
- Métodos de instancia. Se construye el objeto con valores candidatos para los
  parámetros de __init__ y después se llama el método. Si la clase no define
  __init__, se construye sin argumentos.
- Constructores (__init__): se prueba el estado del objeto construido.
- Métodos estáticos (@staticmethod) y de clase (@classmethod): se llaman como
  Clase.metodo(...).
- Funciones anidadas: no se pueden llamar desde afuera. Sus mutantes se prueban
  con las entradas de la función que las contiene. En la lista de funciones
  aparecen como "no soportada: función anidada" y sus mutantes siguen
  contando en el puntaje.
- Las clases anidadas no se detectan: sus puntos de mutación quedan en la
  función detectada que las contiene.

Cuándo una función se marca "no soportada" (no se generan pruebas para ella):
- método o constructor de una clase con decoradores (por ejemplo @dataclass);
- método de una clase que hereda de algo distinto de object y no define su
  propio __init__;
- método de instancia o de clase que no recibe self ni cls;
- parámetros con *args o **kwargs;
- parámetros con un tipo que no es soportado (por ejemplo, una clase propia
  como Producto) o sin tipo que se pueda deducir.
Aun así sus mutantes se miden con las pruebas del proyecto.

Tipos de parámetro soportados:
- int, float, bool, str y None;
- list[T], tuple[T1, ..., Tn], tuple[T, ...] y dict[K, V], con tipos soportados
  adentro (también anidados);
- Optional[T], T | None y None | T;
- los alias List, Tuple, Dict y Optional de typing.
Una anotación sin parámetros (list, tuple o dict a secas) no se soporta: hay
que indicar el tipo de los elementos, por ejemplo list[int] o dict[str, int].
Sin anotación, el tipo se deduce del valor por defecto o de las condiciones de
la función.

Pruebas de estado de objetos:
- En métodos y constructores, además del valor devuelto la prueba generada
  comprueba el estado del objeto (sus atributos) después de la llamada. Solo
  se comparan los atributos cuyo valor se puede escribir como literal.

Otros límites:
- El operador := no está soportado por la gramática.
- Sin especificaciones, las pruebas generadas guardan la salida ACTUAL del
  código. Si el código tiene un error, la prueba lo da por bueno: hay que
  revisar que las salidas sean las correctas. Cuando hay una especificación
  (ver más abajo) esta limitación se resuelve para esa función: la prueba usa
  el valor que tú escribiste, no el que devuelve el código. Cuando una entrada
  lanza una excepción que la función no lanza a propósito, la herramienta la
  muestra como alerta.
- "Posible equivalente" quiere decir que ninguna entrada candidata distinguió
  al mutante del original. No quiere decir que se haya demostrado que sean
  equivalentes. Ejemplo real: en ejemplos/texto, el mutante 10 → 9 de digitos
  no es equivalente, porque con n entre 90 y 99 cambia el resultado, pero las
  candidatas (9, 10 y 11) no lo detectan.
- El intercambio de argumentos solo comprueba el tipo cuando los dos son
  literales. Con variables, se prueba el mutante y las pruebas dirán si lo
  detectan.

Familias de mutantes
--------------------
    relacional   cambia un comparador por otro (< por <= o >=, == por !=, ...)
    aritmetico   cambia un operador aritmético (+ por -, * por /, ...)
    logico       cambia and por or y al revés, y quita not
    constante    cambia números, textos y booleanos por otros valores
    retorno      cambia el valor de un return
    asignacion   cambia += por -=, *= por /= y sus inversos
    sentencia    reemplaza una asignación o una expresión por pass
    indice       cambia un índice x[i] por x[i + 1] o x[i - 1]
    argumentos   intercambia dos argumentos consecutivos de una llamada

Mapa de calor
-------------
En la interfaz, el detalle de una función ([1]) muestra su código con cada
punto de mutación pintado: rojo si el mutante sobrevive, verde si lo detectan
las pruebas y amarillo si es un posible equivalente. Debajo hay una leyenda.
El reporte HTML trae el mismo mapa para cada función, con un tooltip que lista
"#id original → reemplazo: estado". Las funciones anidadas se ven dentro del
código de la función que las contiene.

Clasificación de huecos
-----------------------
A cada mutante que sobrevive se le dice por qué:
- sin cobertura: la línea del mutante no la ejecuta ninguna prueba. Hace falta
  una prueba que llegue hasta ahí.
- sin assert: la línea sí se ejecuta, pero ningún assert distingue el
  resultado. Hace falta un assert más fuerte.
La cobertura se mide corriendo la suite sobre el código original con un plugin
propio de pytest (mutante/cobertura_pytest.py) que usa sys.settrace. Se mide
dos veces: antes (sin las pruebas generadas) y después (con ellas). En la
interfaz aparece como etiqueta "sin cubrir" o "sin assert" en la lista de
mutantes, y en el resumen como "Sobreviven N: X sin cobertura, Y sin assert".

Panel de especificaciones
-------------------------
El panel [5] de la interfaz lista las especificaciones de mutante_specs.py,
con ✓ si el código las cumple, ✗ si no y ! si la especificación tiene un
error. Cada fila muestra "funcion(args) → esperado". El detalle trae la
especificación completa, lo que obtuvo el código, el error si lo hay y los
mutantes que mata la especificación. Se filtra por la función elegida en [1].
Sin mutante_specs.py muestra cómo escribir una.

Oráculo por especificaciones (mutante_specs.py)
-----------------------------------------------
Un oráculo es lo que dice cuál es la respuesta correcta. Por defecto la
herramienta usa como oráculo la salida actual del código. Si pones un archivo
mutante_specs.py en la raíz del proyecto, tú defines las respuestas
correctas.

Formato (una llamada por línea, solo con literales):
    spec("modulo.funcion", [args], esperado, init=[...], estado={...})

- "modulo.funcion" es el nombre del módulo y de la función. Para métodos usa
  "modulo.Clase.metodo".
- [args] son los argumentos de la llamada, en una lista o tupla.
- esperado es el valor que debe devolver (puede ser cualquier literal).
- init=[...] (opcional) son los argumentos del constructor, para métodos.
- estado={...} (opcional) son los atributos que debe tener el objeto después
  de la llamada.
- Los argumentos que falten se completan con los valores por defecto de la
  función, si son literales.

Ejemplo (ejemplos/banco/mutante_specs.py):
    spec("banco.cobrar_cuotas", [100.0, 6], (112.0, 12.0))
    spec("banco.Cuenta.es_vip", [], True, init=["ana", 1000.0])
    spec("banco.Cuenta.depositar", [50.0], 150.0, init=["ana", 100.0],
         estado={"titular": "ana", "saldo": 150.0, "movimientos": 1})

El archivo mutante_specs.py no se analiza como código del proyecto ni se
ejecuta: la herramienta lo lee con ANTLR.

Qué pasa con cada especificación:
- Si el código la cumple, se genera una prueba normal con el valor esperado y
  esa prueba también sirve para matar mutantes. El resumen dice cuántos mata
  cada especificación.
- Si el código NO la cumple, la herramienta lanza una alerta
  "NoCumpleEspecificacion" con lo esperado y lo obtenido, y escribe la prueba
  como xfail estricto (pytest la cuenta como fallo esperado, y avisa si algún
  día pasa). Para esa función NO se generan pruebas de caracterización: no se
  congela un comportamiento que ya se sabe que está mal.
- Si la especificación tiene un error (función que no existe, argumento que no
  es literal, argumentos de más o de menos), se muestra con "!" y no se usa.

Con spec, la limitación de "grabar la salida actual" queda resuelta para esa
función. Para las funciones sin spec todo sigue igual: las pruebas guardan la
salida actual.

Qué es ANTLR y qué es el oráculo
--------------------------------
ANTLR (mutante/analisis.py) lee y entiende el código fuente y el archivo de
especificaciones sin ejecutarlos. Lo hace con tres recorridos del árbol
sintáctico:
- el Listener PuntosDeMutacion encuentra dónde se puede dañar el código;
- el Visitor DatosDeFuncion saca los parámetros, las condiciones y las
  excepciones propias de cada función;
- el Visitor LlamadasSpec lee las llamadas a spec(...) de mutante_specs.py.

El oráculo (mutante/oraculo.py) solo compara valores esperados con valores
observados: decide si una especificación se cumple y si un mutante la rompe.

Ninguno de los dos usa un modelo de lenguaje (LLM) ni servicios externos.

Cómo usa ANTLR
--------------
- La gramática de Python 3 (de grammars-v4) está en gramatica/.
- El Listener recorre el árbol sintáctico para encontrar los puntos de
  mutación.
- El Visitor saca los parámetros, las condiciones y las excepciones propias de
  cada función.
- Otro Visitor lee las especificaciones de mutante_specs.py.
- Los mutantes se arman cortando el texto original con las posiciones de los
  tokens (token.start y token.stop). El lexer de esta gramática descarta
  espacios y comentarios, y reconstruir el código desde los tokens los
  perdería.

Cómo regenerar el parser
------------------------
Solo hace falta si se cambia la gramática. Esto sí necesita Java.
1. pip install antlr4-tools
2. Desde la carpeta gramatica/, correr: python transformGrammar.py
3. Generar el parser con salida en mutante/parser:
       antlr4 -v 4.13.2 -Dlanguage=Python3 -visitor -listener -o ../mutante/parser Python3Lexer.g4 Python3Parser.g4
4. Copiar Python3LexerBase.py y Python3ParserBase.py a mutante/parser.
5. Único cambio manual: en mutante/parser/Python3LexerBase.py, la línea
       from Python3Parser import Python3Parser;
   pasa a
       from .Python3Parser import Python3Parser

Estructura de carpetas
----------------------
    README.txt                  este manual
    requirements.txt            dependencias (antlr4 runtime, pytest, textual)
    pyproject.toml              instalación con pip y comando "mutante"
    pytest.ini                  configuración de pytest de la herramienta
    gramatica/Python3Lexer.g4   gramática del lexer
    gramatica/Python3Parser.g4  gramática del parser
    gramatica/transformGrammar.py     adapta la gramática de Java a Python
    gramatica/Python3LexerBase.py     código de apoyo del lexer
    gramatica/Python3ParserBase.py    código de apoyo del parser
    mutante/__main__.py         línea de comandos y modo sin interfaz
    mutante/modelo.py           clases de datos y cálculo del puntaje
    mutante/analisis.py         recorre el árbol ANTLR: funciones, mutantes y
                                especificaciones
    mutante/candidatos.py       elige las entradas candidatas por función
    mutante/ejecutor.py         copias temporales, corre pytest y prueba mutantes
    mutante/corredor.py         ejecuta una función con entradas dadas y mide líneas
    mutante/cobertura_pytest.py plugin de pytest que mide la cobertura de líneas
    mutante/oraculo.py          compara lo esperado con lo observado (specs)
    mutante/generador.py        crea el archivo test_mutante_<módulo>.py
    mutante/motor.py            une todo: analizar, medir, generar y ciclo
    mutante/reporte.py          reporte HTML con el mapa de calor
    mutante/tui.py              interfaz de terminal (Textual)
    mutante/parser/             parser y lexer generados por ANTLR
    tests/                      pruebas de la herramienta
    tests/motor_falso.py        motor de mentira para probar la interfaz
    docs/RESUMEN_CAMBIOS.md     resumen de los cambios de la versión 2
    ejemplos/notas, tienda, texto, banco
                                proyectos de ejemplo con sus pruebas
    ejemplos/banco/mutante_specs.py
                                especificaciones del ejemplo banco
    ejemplos/banco/reporte.html reporte HTML del ejemplo banco
    ejemplos/<x>/salida.txt     salida del modo sin interfaz sobre cada ejemplo
    ejemplos/<x>/tests/test_mutante_<x>.py
                                pruebas generadas para cada ejemplo

Ejemplos
--------
Salida de: python -m mutante ejemplos/<x> --sin-interfaz
(el texto completo está en ejemplos/<x>/salida.txt)

    Ejemplo   Mutantes   Antes          Después        Pruebas nuevas   Alertas
    notas     22         50 % (11/22)   95 % (21/22)   8                1
    tienda    46         41 % (19/46)   100 % (46/46)  12               0
    texto     29         66 % (19/29)   79 % (23/29)   6                1
    banco     97         10 % (10/97)   85 % (82/97)   17               1

Las pruebas nuevas son los casos generados (notas: 6 + 0 + 2; tienda: 7 + 5;
texto: 3 + 3 + 0; banco: 2 + 3 + 2 + 2 + 3 + 2 + 1 + 0 + 2). Alertas:
notas.promedio([]) lanza ZeroDivisionError, texto.primero([]) lanza
IndexError y, en banco, cobrar_cuotas(100.0, 12) no cumple su especificación
(NoCumpleEspecificacion).

El ejemplo banco usa clases y un archivo mutante_specs.py. Con --reporte
escribe además ejemplos/banco/reporte.html.

Pruebas de la herramienta
-------------------------
    .venv/bin/python -m pytest      (Windows: .venv\Scripts\python -m pytest)
