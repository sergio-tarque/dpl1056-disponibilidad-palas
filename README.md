# Disponibilidad y malos actores de la flota de palas LHD

[![pipeline](https://github.com/sergio-tarque/dpl1056-disponibilidad-palas/actions/workflows/pipeline.yml/badge.svg)](https://github.com/sergio-tarque/dpl1056-disponibilidad-palas/actions/workflows/pipeline.yml)

**Página publicada:** https://sergio-tarque.github.io/dpl1056-disponibilidad-palas/

> **Big Idea.** La disponibilidad de la flota subió de 68,5 % a 76,6 % en 12 meses. Desde mayo de 2026 cumple
> la meta todos los meses salvo octubre (68,7 %), y esa caída no fue desgaste: fue la revisión del dispositivo
> hombre ausente en 25 equipos, con 596 h detenidas, tras un accidente en otra faena. La flota está en condiciones
> de sostener la meta; el siguiente foco es el motor diésel, que concentra la mayor parte de las horas por fallas.

*La Big Idea de la página se recalcula con cada actualización; este texto corresponde a los datos al 08-12-2026.*

Proyecto integrador del curso DPL1056 · Herramientas y entornos para ciencia de datos (UDLA).

## 1. Audiencia y decisión

- **Audiencia:** jefatura de mantenimiento y planificación de una flota de palas de extracción subterránea (LHD),
  con tres niveles de lectura en la página: Gerencia, Jefes de Turno y Supervisores.
- **Decisión que apoya:** qué equipos y sistemas priorizar en el plan de mantenimiento, y si atacar la
  **frecuencia** de las fallas (MTBF) o su **duración** (MTTR) para sostener la meta de disponibilidad física (70 %).
- **Preguntas:** ¿qué equipos y flotas están bajo la meta y por qué? ¿Qué sistemas y modos de falla explican
  las horas no programadas? ¿Cuánto del tiempo disponible se usa realmente?

## 2. Qué muestra la página

| Pestaña | Para quién | Contenido |
|---|---|---|
| **Análisis 2026** (abre por defecto) | Informe del proyecto | Indicadores del año, 4 figuras con títulos calculados (DF por equipo, tendencia semanal, jack-knife interactivo, Pareto de sistemas), ranking, hallazgos, recomendación y perfil de calidad |
| **Gerencia** | Lo macro, 12 meses | DF y DMec con tendencia, utilización por flota, equipos disponibles, semáforo de la meta, programado vs no programado |
| **Jefes de Turno** | La semana | Malos actores (agudo, crónico), comentarios de las mayores detenciones, utilización por equipo, jack-knife semanal, pérdidas, sistemas, modos, demoras y empresas |
| **Supervisores** | Turno a turno | Eventos de la semana con buscador, fallas repetidas, detenciones de más de 24 h, turno A vs B |

Los selectores de año, semana y flota funcionan sin servidor: el pipeline precalcula todas las combinaciones.
El botón **Actualizar** abre GitHub Actions para volver a ejecutar el pipeline (*Run workflow*).

## 3. Cómo reproducir

### En GitHub Codespaces (sin instalar nada)

1. En el repositorio: **Code → Codespaces → Create codespace on main**. El devcontainer instala Python 3.12 y las dependencias.
2. En la terminal:

```bash
pytest
ruff check .
python src/pipeline.py --salida site
```

3. Abrir `site/index.html` (clic derecho → *Open with Live Server* o descargarlo).

### En un PC local (Python 3.12)

```bash
git clone https://github.com/sergio-tarque/dpl1056-disponibilidad-palas.git
cd dpl1056-disponibilidad-palas
python -m pip install -r requirements.txt
python -m pytest
python src/pipeline.py --salida site
```

En Windows, si `python` o `pip` no se reconocen, usar `py -m pip ...`, `py -m pytest` y `py src/pipeline.py ...`.

**Opciones del pipeline:** `--salida` (carpeta de la página), `--local` y `--onemine-local` (usar CSV locales en vez
de descargarlos), `--url` (otra URL de datos) y `--meta` (meta de disponibilidad, 0,70 por defecto).
Si la descarga falla, se usa la copia en `data/cache/`; si falta OneMine, la página se genera sin utilización.

### Automatización (GitHub Actions)

`.github/workflows/pipeline.yml` ejecuta `ruff`, `pytest` y el pipeline:
- en cada **pull request** (pruebas y pipeline, sin publicar);
- en cada push a **main**, cada **lunes** a las 12:00 UTC y a mano (**Run workflow**): además publica la página en GitHub Pages.

`main` está protegida: los cambios entran solo por pull request con una aprobación y el check `build` en verde.

## 4. Estructura del repositorio

```
.
├── .devcontainer/devcontainer.json   # entorno de Codespaces
├── .github/workflows/pipeline.yml    # pruebas, pipeline y publicación
├── data/                             # datos anonimizados + README de datos
├── herramientas/preparar_onemine.py  # anonimiza cada exportación nueva de OneMine (se ejecuta en el PC del autor)
├── notebooks/exploracion.ipynb       # exploración inicial
├── src/
│   ├── datos.py      # descarga con caché, limpieza, unión de traslapes, indicadores, metas, stand-by y notas
│   ├── figuras.py    # 4 figuras (PNG y HTML plotly) con títulos calculados
│   ├── tablero.py    # datos del tablero (semanas × flotas) y clasificación de malos actores
│   ├── tablero.html  # marcado y JavaScript del tablero con pestañas
│   └── pipeline.py   # punto de entrada: python src/pipeline.py --salida site
├── tests/test_datos.py
├── pyproject.toml    # configuración de ruff y pytest
└── requirements.txt  # versiones fijadas
```

## 5. Datos

- **Fuentes:** Tabla Maestra de mantenimiento de la faena (eventos de detención, 01-01-2024 a 08-12-2026) y
  sistema de despacho OneMine (estados de cada equipo, 2026). Detalle en [`data/README.md`](data/README.md).
- **Acceso por código:** el pipeline descarga los CSV desde `raw.githubusercontent.com` de este repositorio.
- **Anonimización:** flotas (Flota 1, 2, 3), equipos (Equipo N), empresas (EMPRESA 1…13), personas y lugares
  en texto libre. La llave de equivalencias y los datos originales **no** están en el repositorio.
  Uso académico autorizado por el docente (correo del 06-12-2026).
- **Definiciones:** tiempos reales (traslapes unidos por equipo), día productivo de 08:00 a 08:00, semanas de
  lunes a domingo. DF = (horas calendario − detenidas) / calendario; fallas = códigos de detención NP únicos;
  MTBF = horas disponibles / fallas; MTTR = horas NP / fallas; utilización = operativas / (operativas + demoras).
- **Metas:** DF ≥ 70 %, MTBF ≥ 27,1 h, MTTR ≤ 10,4 h. Equipos 5 y 8 en stand-by: fuera del jack-knife.
- **Actualización:** se reemplazan los CSV de `data/` (OneMine con `herramientas/preparar_onemine.py`) y el
  pipeline vuelve a publicar la página.
- **Licencia:** código bajo MIT (ver `LICENSE`); los datos solo para fines académicos de este curso.

## 6. Hallazgos principales

- 12 de 36 equipos activos quedaron bajo la meta de 70 % en 2026.
- Tres sistemas (motor diésel, hidráulico y chasis) concentran el 64,6 % de las horas NP por fallas.
- En octubre de 2026 la revisión del dispositivo hombre ausente explicó la caída de la disponibilidad.
- Las palas operan alrededor del 28 % de su tiempo disponible; las mayores demoras son la mantención del chancador,
  la falta de operador y la tolva llena (OneMine).
- Cruzar las dos fuentes revela detenciones no registradas en la Tabla Maestra (equipos sin operar en OneMine).

## 7. Equipo, contribuciones y uso de IA

- **Sergio Tarque Véliz** ([@sergio-tarque](https://github.com/sergio-tarque)), trabajo individual (Grupo 1):
  preparación y anonimización de datos, catálogo de fallas, pipeline, figuras, tablero, pruebas y automatización.
- **Cuenta revisora auxiliar** [@sstarque2](https://github.com/sstarque2): segunda cuenta del mismo autor, usada para
  revisar y aprobar los pull requests, por indicación del docente para quienes trabajan solos.
- **Diseño del tablero:** el diseño es del autor y parte de la maqueta de un tablero de malos actores que él
  mismo elaboró en un curso anterior del diplomado. Esa base se fue mejorando a medida que se revisaban los
  avances del proyecto: se agregaron pestañas por nivel de lectura (Gerencia, Jefes de Turno y Supervisores),
  la utilización desde OneMine, los comentarios de las mayores detenciones y el tratamiento de los equipos en
  stand-by. Además, se incorporó el botón **Actualizar**, tomando como referencia el tablero que mostró el docente
  en la última clase.
- **Uso de IA:** se usó Claude (Anthropic) como asistente para unificar y anonimizar los datos, escribir y
  depurar el código del pipeline, el tablero y las pruebas, y redactar textos, siguiendo el diseño y las
  indicaciones del autor. Todas las decisiones de negocio
  (definiciones de indicadores, metas, reglas de clasificación de fallas, equipos en stand-by y causas de las
  caídas) las tomó y validó el autor con su conocimiento de la faena; los resultados se contrastaron con su
  tablero de disponibilidad.
