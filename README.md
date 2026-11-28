# Sergio – Chatbot para prueba de Turing (v2)

Aplicación web local que simula a **Sergio**, un joven mexicano, con el objetivo de dificultar que el participante distinga si habla con una persona o un sistema automatizado. Backend en Python + Flask; frontend en HTML/CSS/JS sin frameworks.

## Requisitos

- Python 3.11+
- Clave de API de Gemini (gratuita en [aistudio.google.com](https://aistudio.google.com))

## Instalación

```bash
# 1. Clonar / descomprimir el proyecto
cd <carpeta-del-proyecto>

# 2. Crear entorno virtual (recomendado)
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Configurar variables de entorno
cp .env.example .env
# Editar .env y pegar tu GEMINI_API_KEY (obtener en https://aistudio.google.com/apikey)
```

## Ejecución

```bash
python app.py
```

Abre tu navegador en **http://127.0.0.1:5000**

Al arrancar el servidor imprime en consola **`Gemini OK (modelo)`** si la clave y el modelo son válidos, o **`ERROR Gemini: ...`** si no.

## Modo simulado (sin clave de Gemini)

Edita `.env` y pon `MODO_SIMULADO=1`. Las llamadas a Gemini se omiten y se usan respuestas fijas. Útil para probar la interfaz y los retardos sin clave ni cuota.

## Prueba rápida de retardos

Edita `config/parametros.json` y pon `"factor_tiempo": 0.1`. Todos los retardos se reducen al 10 %. Restablece a `1.0` antes de usar con participantes.

## Modelo

El campo `"modelo"` en `config/parametros.json` acepta cualquier ID de modelo Gemini disponible en tu cuenta. Verifica IDs vigentes en [aistudio.google.com](https://aistudio.google.com/). Valor por defecto: `gemini-2.5-flash-lite-preview-06-17` (puede cambiar; actualízalo si falla).

## Recarga de configuración sin reiniciar

Después de editar cualquier JSON en `config/`, haz una petición POST a:
```
POST http://127.0.0.1:5000/api/recargar-config
```
Los cambios se aplican de inmediato (no afecta las sesiones activas en curso).

## Editar los JSON de configuración

| Archivo | Qué controla |
|---|---|
| `config/persona.json` | Datos de Sergio: nombre, edad, gustos, familia, etc. |
| `config/estilo.json` | Modismos, muletillas, glosas, frases de cierre/error, mensaje inicial. |
| `config/parametros.json` | Modelo, retardos, probabilidades, textos de revelación, privacidad y despedida forzada. |

Cada JSON incluye un campo `"_ayuda"` con la descripción de cada campo. Para aplicar cambios sin reiniciar el servidor, haz `POST /api/recargar-config`.

## Estructura de archivos

```
app.py               – Servidor Flask, rutas y gestión de sesión
classifier.py        – Clasificador de mensajes (Gemini + fallback)
behavior.py          – Lógica de comportamiento y retardos
generator.py         – Generación de respuestas con Gemini
config/
  persona.json       – Datos del personaje
  estilo.json        – Modismos y frases
  parametros.json    – Parámetros del sistema
static/
  index.html         – Interfaz de chat
  style.css          – Estilos
  app.js             – Lógica del frontend
requirements.txt
.env.example
```

## Notas de privacidad

- Ningún mensaje se guarda en disco.
- El historial vive solo en memoria y se borra con "Nueva conversación" o al reiniciar el servidor.
- Los mensajes se envían a la API de Gemini (Google) para generar respuestas; los términos de servicio de Google aplican.
