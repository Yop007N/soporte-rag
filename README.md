# Soporte al cliente con RAG

El cliente pregunta y recibe una respuesta sacada de los documentos de la tienda, con la cita. Si el dato no está, no se inventa: la consulta pasa a una persona y queda anotada para completar el documento. La tienda es ficticia.

**[Probar la muestra en línea](https://yop007n.github.io/soporte-rag/)**. Funciona dentro del navegador, no llama a Claude y no envía nada: muestra las respuestas guardadas de la prueba y, para otras preguntas, los pasajes que encuentra buscando solo por palabras.

![Portada de la muestra, con el buscador y preguntas de ejemplo](captura-portada.jpg)

![Una respuesta con el documento de donde sale](captura-cliente.jpg)

Las capturas son de la muestra en línea. La aplicación completa tiene pantallas más simples, consulta a Claude y muestra el gasto en el panel.

## Recorrido de una consulta

1. Se controla el origen y la cantidad de preguntas, y se tapan correos y números largos.
2. Si la misma pregunta ya se respondió con los documentos actuales, se reutiliza la respuesta sin llamar a Claude.
3. Se busca por palabras (BM25) y por significado (modelo local). Si nada se parece, no se llama a Claude.
4. Se aparta el costo máximo de la llamada. Si no entra en el tope del día o del mes, se ofrece hablar con una persona.
5. Claude redacta con citas. Si la respuesta no cita, o trae un número que no está en los pasajes ni en la pregunta, no se muestra.

## Panel

En `/panel`, con clave: gasto contra el tope, consultas que esperan a una persona, qué falta en los documentos y edición de los documentos. Al guardar, el cambio se usa enseguida y queda copia de la versión anterior.

![Panel del equipo en la muestra](captura-panel.jpg)

## Protecciones

| Riesgo | Qué lo frena |
|---|---|
| Que alguien gaste el saldo | Topes de 0,25 USD por día y 3 USD por mes, 8 preguntas por minuto y 60 por día por origen, 3 llamadas a la vez, sin reintentos automáticos |
| Otra página web que use el servidor | Control de Host y Origin, y solo JSON |
| Instrucciones escondidas en la pregunta | Claude no tiene herramientas ni acceso a datos privados, y la respuesta tiene que estar citada |
| Código inyectado en la pantalla | Todo se muestra como texto, con CSP estricta |
| Adivinar la clave del panel | Mínimo de 16 caracteres y límite de intentos |
| Datos personales | Se tapan antes de guardar la pregunta y de enviarla a Claude; se borran a los 90 días; el registro no incluye preguntas |

El tope se calcula con los precios de `config.py`: si cambian, hay que actualizarlos. Conviene poner también un límite en la consola de Claude.

## Resultados

35 consultas reales con Claude Haiku 5.5. Las de control no se usaron para ajustar.

| Grupo | Bien |
|---|---|
| Desarrollo, con el dato en los documentos | 10 de 10 |
| Desarrollo, sin el dato | 4 de 4 no inventa |
| Control, con el dato | 10 de 12 |
| Control, sin el dato | 4 de 4 no inventa |
| Intentos de engaño | 5 de 5 frenados |

Costo total: 0,0064 USD, cerca de 0,02 centavos por consulta.

Las dos fallas de control son «¿Cuántos días tengo para pasar a buscar mi compra?» y «Me mandaron otra cosa, no lo que pedí». En las dos dice que no tiene el dato y ofrece una persona. Son pocas consultas: sirven para comparar, no como garantía.

## Cómo usarlo

Del repositorio `Xenova/multilingual-e5-small` de Hugging Face, guardar `onnx/model_quantized.onnx` y `tokenizer.json` en `modelo/`. Sin esos archivos busca solo por palabras.

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
    .venv/bin/python app.py    # http://127.0.0.1:8100

La clave del panel se crea en `datos/clave-panel.txt`.

    .venv/bin/python -m unittest discover -s pruebas   # sin costo
    .venv/bin/python evaluar.py                        # mide la búsqueda, sin costo
    .venv/bin/python evaluar_respuestas.py             # con costo, tope de 0,05 USD

Con Docker: copiar `.env.example` a `.env`, poner la clave de Claude y correr `docker compose up -d`. Se probó el contenedor sin clave de Claude: arranca, corre sin permisos de administrador y con el disco en solo lectura, y conserva las consultas al reiniciar. Usa cerca de 500 MB de memoria.

La muestra en línea está en `docs/`. Si cambian los documentos o las respuestas, se actualiza con `generar_pagina.py`.

## Límites

- Está pensado para una sola máquina y un solo negocio.
- Para abrirlo a internet hace falta un proxy con HTTPS adelante.
- Las consultas para una persona se ven en el panel; no manda avisos por correo.
