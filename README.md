# BlackMamba Tuner

Afinador cromático de escritorio con un diapasón interactivo y seis referencias para guitarra en afinación estándar, con A4 = 440 Hz.

## Afina de oído o con el micrófono

1. Elige **Guitarra** en el selector de temas. El diapasón muestra las cuerdas de la 6.ª grave a la 1.ª aguda.
2. Pulsa una cuerda en pantalla para escuchar la nota objetivo. La lectura del micrófono espera a que termine la referencia y se disipe su sonido.
3. Toca esa cuerda en tu guitarra. El color identifica la cuerda detectada. Si marca **FLAT**, sube la afinación. Si marca **SHARP**, bájala. El indicador marca **IN TUNE** dentro de ±3 cents.
4. Deja sonar la nota. El detector sigue una señal más tenue después de reconocer la cuerda. Si pierde la señal brevemente, conserva la nota y retira la aguja hasta recuperar una lectura fiable.

| Cuerda | Nota | Frecuencia | Color |
| --- | --- | ---: | --- |
| 6 · grave | E2 | 82.41 Hz | Rosa |
| 5 | A2 | 110.00 Hz | Naranja |
| 4 | D3 | 146.83 Hz | Amarillo |
| 3 | G3 | 196.00 Hz | Verde |
| 2 | B3 | 246.94 Hz | Cian |
| 1 · aguda | E4 | 329.63 Hz | Violeta |

## Compara la forma de onda

La línea continua muestra el micrófono. La línea discontinua muestra una sinusoidal a la frecuencia objetivo. Ambas se alinean cerca del centro para que puedas comparar el período hacia los extremos. La gráfica normaliza la amplitud para que siga siendo legible al bajar el volumen. Los armónicos de una guitarra dan forma a la onda y se conservan en la línea del micrófono. Usa la aguja en cents para el ajuste fino.

## Instala y abre

Requiere Python 3.11 o posterior y una entrada de audio compatible con PortAudio. En macOS, concede acceso al micrófono si el sistema lo solicita.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
blackmamba-tuner --guitar
```

Pulsa **Start tuner** para abrir la entrada predeterminada. El selector guarda el tema. Los tonos de referencia también se pueden reproducir con el micrófono pausado.

## Modo residente en macOS

En una instalación con el agente `com.blackmamba.guitar-tuner`, el icono de guitarra de la barra de menú permite mostrar la ventana, controlar el micrófono y salir. Cerrar la ventana deja disponible el afinador en el menú. **Salir** detiene la captura, la reproducción y los trabajadores de análisis.

```sh
blackmamba-tuner-doctor status
blackmamba-tuner-doctor open
blackmamba-tuner-doctor stop
blackmamba-tuner-doctor restart
```

El doctor consulta `launchd` y el estado reciente del proceso. El reinicio espera que termine el proceso anterior antes de abrir otro. El audio se analiza localmente y el afinador no guarda grabaciones.

## Detector y pruebas

El detector usa una diferencia YIN calculada por FFT, interpolación del período con resolución de submuestra y una mediana corta para la aguja. Los seis tonos de referencia se sintetizan al abrir la app, con armónicos y envolventes de ataque y caída. El panel de contexto musical conserva su estimación de tonalidad.

En una prueba local de 30 señales sintéticas de guitarra con armónicos, ruido y desviaciones de ±25 cents, el tiempo mediano de cómputo pasó de **19.75 a 0.17 ms** por ventana y el error máximo, de **5.64 a 0.85 cents**. El detector analiza ventanas de 4096 muestras, unos 93 ms a 44.1 kHz. La cifra de cómputo excluye la captura y el refresco visual. Las pruebas de decaimiento incluyen cambios de frecuencia y señales de hasta 0.0015 de amplitud nominal, con ruido controlado.

```sh
python -m pytest -q
ruff check src tests scripts
```
