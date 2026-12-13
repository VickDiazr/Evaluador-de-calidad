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

Windows:
    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt

Uso
---
    python -m mutante <carpeta del proyecto>
    python -m mutante <carpeta del proyecto> --sin-interfaz

Opciones:
    --sin-interfaz  corre el ciclo completo sin abrir la interfaz. Imprime los
                    avisos y un resumen en texto plano. Sale con código 0, o
                    con 1 si hubo un error.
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
    1 a 4      ir al panel de funciones, mutantes, pruebas o alertas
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
- Solo funciones de nivel superior.
- Parámetros de tipo int, float, bool, str y listas de esos tipos.
- El operador := no está soportado por la gramática.
- Las pruebas generadas guardan la salida ACTUAL del código. Si el código tiene
  un error, la prueba lo da por bueno: hay que revisar que las salidas sean las
  correctas. Cuando una entrada lanza una excepción que la función no lanza a
  propósito, la herramienta la muestra como alerta.
- "Posible equivalente" quiere decir que ninguna entrada candidata distinguió
  al mutante del original. No quiere decir que se haya demostrado que sean
  equivalentes. Ejemplo real: en ejemplos/texto, el mutante 10 → 9 de digitos
  no es equivalente, porque con n entre 90 y 99 cambia el resultado, pero las
  candidatas (9, 10 y 11) no lo detectan.

Cómo usa ANTLR
--------------
- La gramática de Python 3 (de grammars-v4) está en gramatica/.
- El Listener recorre el árbol sintáctico para encontrar los puntos de
  mutación.
- El Visitor saca los parámetros, las condiciones y las excepciones propias de
  cada función.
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
    pytest.ini                  configuración de pytest de la herramienta
    gramatica/Python3Lexer.g4   gramática del lexer
    gramatica/Python3Parser.g4  gramática del parser
    gramatica/transformGrammar.py     adapta la gramática de Java a Python
    gramatica/Python3LexerBase.py     código de apoyo del lexer
    gramatica/Python3ParserBase.py    código de apoyo del parser
    mutante/__main__.py         línea de comandos y modo sin interfaz
    mutante/modelo.py           clases de datos y cálculo del puntaje
    mutante/analisis.py         recorre el árbol ANTLR: funciones y mutantes
    mutante/candidatos.py       elige las entradas candidatas por función
    mutante/ejecutor.py         copias temporales, corre pytest y prueba mutantes
    mutante/corredor.py         ejecuta una función con entradas dadas y mide líneas
    mutante/generador.py        crea el archivo test_mutante_<módulo>.py
    mutante/motor.py            une todo: analizar, medir, generar y ciclo
    mutante/tui.py              interfaz de terminal (Textual)
    mutante/parser/             parser y lexer generados por ANTLR
    tests/                      pruebas de la herramienta
    tests/motor_falso.py        motor de mentira para probar la interfaz
    ejemplos/notas, tienda, texto
                                proyectos de ejemplo con sus pruebas
    ejemplos/<x>/salida.txt     salida del modo sin interfaz sobre cada ejemplo
    ejemplos/<x>/tests/test_mutante_<x>.py
                                pruebas generadas para cada ejemplo

Ejemplos
--------
Salida de: python -m mutante ejemplos/<x> --sin-interfaz
(el texto completo está en ejemplos/<x>/salida.txt)

    Ejemplo   Mutantes   Antes          Después        Pruebas nuevas   Alertas
    notas     22         50 % (11/22)   95 % (21/22)   8                1
    tienda    42         38 % (16/42)   100 % (42/42)  12               0
    texto     25         64 % (16/25)   80 % (20/25)   6                1

Las pruebas nuevas son los casos generados (notas: 6 + 0 + 2; tienda: 7 + 5;
texto: 3 + 3 + 0). Alertas: notas.promedio([]) lanza ZeroDivisionError y
texto.primero([]) lanza IndexError.

Pruebas de la herramienta
-------------------------
    .venv/bin/python -m pytest      (Windows: .venv\Scripts\python -m pytest)
