# q10_project — ETL Académico USM

Pipeline ETL que extrae datos académicos desde la **API Q10** (sistema de gestión académica) de la **Institución Universitaria de Santa Marta (USM)**: cancelaciones, rendimiento académico (notas), inasistencias, clasificación de estudiantes y catálogo de cursos. Los datos se limpian, transforman y consolidan para alimentar KPIs institucionales con segmentación por sede, programa, nivel, calendario, grupo y jornada.

---

## Requisitos

- Python >= 3.10
- Clave de API Q10

## Instalación

### Windows (PowerShell)
```powershell
git clone <repo>
cd q10_project
python -m venv venv
.\venv\Scripts\Activate
pip install -r requirements.txt
copy .env.example .env
# Editar .env con tu Q10_API_KEY
```

### Linux / macOS (bash)
```bash
git clone <repo>
cd q10_project
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Editar .env con tu Q10_API_KEY
```

## Uso

### CLI

Los comandos son idénticos en ambos sistemas:

```bash
# Ejecutar todos los módulos en orden
python main.py

# Pipeline completo sin notas (mucho más rápido)
python main.py rapido

# O ejecutar módulos individuales
python main.py cursos        # Catálogo de cursos
python main.py cancelados    # Cancelaciones + edades
python main.py notas         # Notas (filtra estudiantes cancelados)
python main.py estudiantes   # Clasificación de estudiantes
python main.py inasistencias # Inasistencias detalladas + enriquecidas por sede/programa/nivel/grupo
python main.py consolidar    # Tabla dimensional unificada
python main.py excel         # Genera archivos .xlsx para revisión manual
python main.py reporte       # Reporte bajo rendimiento (CSV + Excel por área/asignatura/curso)
python main.py reporte_inasistencias  # Reporte inasistencias (8 tablas CSV + Excel)
python main.py conteo        # Conteo estudiantes (Matriculados/Activos/Cancelados por prog./sede/semestre)
python main.py permanencia   # Matriculados y permanencia por cohorte de ingreso (ver semestre.json)
                              #   No forma parte de 'todo'/'rapido': recorre varios periodos vía API,
                              #   ejecutar aparte cuando se necesite actualizar el seguimiento de permanencia
python main.py periodos      # Solo GET /periodos (debug: ids, ventanas de fecha, qué periodos ya iniciaron)
```

### Análisis exploratorio

Los notebooks son **autocontenidos** (no importan `src/`), se abren desde la raíz del proyecto:

```bash
# Activar entorno primero (ver Instalación)
jupyter notebook notebooks/
```

## Estructura del proyecto

```
q10_project/
├── main.py                     # Orquestador ETL (CLI: todo, rapido, +10 módulos)
├── semestre.json               # Config externa: periodo, cortes, programas, calendario_2
├── requirements.txt
├── .env.example
├── README.md
│
├── src/
│   ├── config.py               # API_KEY, URL, periodos, programas, fechas
│   ├── utils.py                # logging, retry, guardar CSV/parquet
│   ├── extract_cursos.py       # GET /cursos
│   ├── extract_notas.py        # GET /evaluaciones/cuantitativo/notas
│   ├── transform_notas.py      # Pivot seguimientos, Calendario (1/2), Nota final, limpia Nombre_asignatura
│   ├── extract_inasistencias.py# GET /inasistencias
│   ├── extract_cancelados.py   # GET /matriculas-canceladas
│   ├── extract_edades.py       # GET /estudiantes/{codigo} (edad, género)
│   ├── extract_estudiantes.py  # GET /estudiantes (clasificación)
│   ├── analisis_inasistencias.py # Clasificación de inasistencias por calendario/seguimiento
│   ├── reporte_bajo_rendimiento.py # Tablas bajo rendimiento → CSV/Excel (4 hojas)
│   ├── reporte_inasistencias.py    # Tablas de inasistencias → CSV/Excel (8 hojas)
│   ├── extract_periodos.py         # GET /periodos → ventanas de fecha reales + colapso de sub-periodos
│   ├── extract_estudiantes_historico.py # GET /estudiantes por cada periodo descubierto en /periodos
│   ├── observaciones_matricula.py  # Registro append-only de presencia por periodo (ver abajo)
│   ├── reporte_permanencia.py      # Cohorte (por Fecha_matricula) + permanencia → CSV/Excel (7 hojas)
│   ├── consolidar.py           # Consolidación y KPIs
│   └── generar_excel.py        # Datasets a .xlsx
│
├── notebooks/
│   ├── analisis_cancelados.ipynb
│   ├── conteo_estudiantes.ipynb
│   ├── inasistencias_por_seguimiento.ipynb
│   ├── bajo_rendimiento.ipynb        # Nota < 3.0 por área/asignatura/curso + estudiantes_revisión
│   │                                  #   Incluye columnas individuales de seguimiento
│   ├── conteo_estudiantes.ipynb      # Conteo por programa/sede/semestre + Activos/Cancelados
│   ├── inasistencias_por_seguimiento.ipynb
│   └── dashboard_informe.ipynb       # (futuro)
│
├── tests/                      # 140 tests
│   ├── conftest.py                 # Fixtures compartidos (df_inasistencias_muestra, df_notas_muestra, df_estudiantes_muestra)
│   ├── test_extract_edades.py
│   ├── test_utils.py
│   ├── test_transform_notas.py
│   ├── test_consolidar.py
│   ├── test_analisis_inasistencias.py
│   ├── test_reporte_bajo_rendimiento.py
│   ├── test_reporte_inasistencias.py
│   ├── test_extract_periodos.py
│   ├── test_reporte_permanencia.py
│   └── test_observaciones_matricula.py
│
└── data/
    ├── raw/                    # Datos crudos
    │   ├── cursos.{parquet,csv}
    │   ├── notas_raw.{parquet,csv}
    │   ├── notas_pivot.{parquet,csv,xlsx}
    │   ├── inasistencias_{agregado,detalle,enriquecido}.{parquet,csv,xlsx}
    │   ├── cancelados.{parquet,csv,xlsx}
    │   ├── estudiantes.{parquet,csv,xlsx}
    ├── reportes/
    │   ├── bajo_rendimiento.xlsx       (4 hojas: área, asignatura, curso, estudiantes_revisión)
    │   ├── bajo_rendimiento_*.csv
    │   ├── inasistencias.xlsx           (8 hojas: programa, módulo, seguimiento, sede, cruzadas, resumen, asignatura)
    │   ├── inasistencias_*.csv
    │   ├── conteo_estudiantes.{csv,xlsx}  (Matriculados/Activos/Cancelados)
    └── processed/
        ├── consolidado_notas.{parquet,csv}
        └── resumen_informe.xlsx
```

## Configuración

### `semestre.json` (cambia cada periodo)

Archivo JSON externo con toda la configuración específica del semestre. Se modifica sin tocar código.

| Campo | Descripción |
|---|---|
| `periodo` | Número del periodo académico (ej: 7) |
| `programas` | Códigos API de programas tecnológicos USM |
| `excluir_programas` | Programas excluidos (TecLab, CIES, Diplo) |
| `fecha_inicio_inasistencias` | Inicio del rango (`"2026-08-10"`) |
| `calendario_2.programas_moda` | `Codigo_programa` de Moda en Calendario 2. Se define por periodo; periodo 7 vacío (Moda en Calendario 1 este semestre) |
| `calendario_2.programas_turismo_marketing` | `Codigo_programa` de Turismo/Marketing en Calendario 2 (solo semestre 01). Periodo 7 vacío (todos los programas en Calendario 1) |
| `calendario_2.semestre` | Semestre que aplica para Calendario 2 en Turismo/Marketing (`"01"`) |
| `cortes_a` | Fechas de corte calendario A |
| `cortes_b` | Fechas de corte calendario B |
| `etiquetas_seguimiento` | Etiquetas de seguimiento (`["Seguimiento 1", ...]`) |
| `periodos_permanencia` | **Opcional**, por defecto `{}`. Los periodos para el reporte de permanencia se descubren automáticamente vía `GET /periodos` (incluye periodos futuros ya creados en Q10 pero aún no iniciados, que se excluyen solos). Si se define aquí (`{"2025-2": [4, 5], "2026-1": [6]}`), actúa como filtro y fija manualmente qué etiquetas extraer — también es el respaldo si `/periodos` no responde (en ese caso no hay fechas reales y las hojas de cohortes/permanencia se omiten, ver abajo) |

### `src/config.py`

| Variable | Descripción |
|---|---|
| `API_KEY` | Clave de autenticación Q10 (desde `.env`) |
| `BASE_URL` | `https://api.q10.com/v1` |
| `PERIODOS` | Cargado desde `semestre.json` |
| `PROGRAMAS` | Cargado desde `semestre.json` |
| `EXCLUIR_PROGRAMAS` | Cargado desde `semestre.json` |
| `CALENDARIO_2_PROGRAMAS_MODA` | `Codigo_programa` de Moda C2 |
| `CALENDARIO_2_PROGRAMAS_TURISMO_MARKETING` | `Codigo_programa` de Turismo/Marketing C2 |
| `CALENDARIO_2_SEMESTRE` | Semestre que aplica C2 (`"01"`) |
| `CORTES_A` / `CORTES_B` | Fechas de corte |
| `FECHA_INICIO_INASISTENCIAS` | Cargado desde `semestre.json` |

## Arquitectura del pipeline

```
main.py  (CLI: python main.py [módulo] — disponible: todo, rapido, cursos, cancelados, notas, estudiantes, inasistencias, consolidar, excel, reporte, reporte_inasistencias, conteo, permanencia, periodos)
│
├── cursos
│   └── GET /cursos → data/raw/cursos.parquet
│
├── cancelados
│   ├── GET /matriculas-canceladas (periodo × programa)
│   ├── GET /estudiantes/{codigo} (edad, género)
│   ├── Sede = primer segmento de Nombre_programa ("SEDE - JORNADA - PROGRAMA")
│   │   Nombre_nivel (Semestre) ya viene del API
│   └── → data/raw/cancelados.{csv,parquet}
│
├── notas
│   ├── (usa cursos.parquet para obtener consecutivo_curso por periodo)
│   ├── GET /evaluaciones/cuantitativo/notas?Consecutivo_curso={id}
│   ├── transform: extrae primeros 3 parámetros padre, renombra a
│   │   Primer/Segundo/Tercer Seguimiento, asigna Grupo (A/B/C) del nombre del curso
│   │   Sede = primer segmento de Nombre_programa ("SEDE - JORNADA - PROGRAMA")
│   │   asigna Calendario (1/2) según listas de semestre.json (calendario_2.*):
│   │     periodo 7: ambas listas vacías → todos los programas en Calendario 1
│   │     (incluye Moda, que en otros periodos puede estar en Calendario 2)
│   │   Nota final = fillna(0) × [0.3, 0.3, 0.4] (todos)
│   ├── limpia Nombre_asignatura (quita prefijo "{codigo}-")
│   ├── filtra estudiantes que aparecen en cancelados (Numero_identificacion)
│   └── → data/raw/notas_pivot.parquet (Nombre_nivel se agrega después, ver estudiantes)
│
├── estudiantes
│   ├── GET /estudiantes?Periodo={id} (con paginación)
│   ├── merge Grupo + Calendario desde notas_pivot (por Numero_identificacion)
│   ├── columna Estado (Activo/Cancelado) comparando con cancelados.parquet
│   ├── reescribe notas_pivot agregando Nombre_nivel (Semestre) por Numero_identificacion
│   └── → data/raw/estudiantes.{parquet,csv}
│
├── inasistencias
│   ├── GET /inasistencias?Fecha_inicio={}&Fecha_fin={}
│   ├── filtra módulos no relevantes (CIES, TecLab)
│   ├── limpia Nombre_modulo (quita prefijo numérico)
│   ├── agrega Sede + Nombre_nivel (desde estudiantes.parquet) a agregado y detalle crudos
│   ├── enriquece (detalle) con Sede, Programa, Semestre, Calendario (1/2), Grupo, Seguimiento
│   │   Calendario 2 según listas de semestre.json; periodo 7 vacías → todos en Calendario 1
│   └── → data/raw/inasistencias_{agregado,detalle,enriquecido}.parquet
│
├── consolidar
│   ├── merge: notas_pivot + clasificación estudiantes (por Numero_identificacion)
│   └── → data/processed/consolidado_notas.parquet
│       → data/processed/resumen_informe.xlsx       (5 hojas de KPIs)
│
├── excel
│   └── convierte datasets a .xlsx (notas_pivot partido en 6 hojas)
│
├── reporte
│   └── genera bajo_rendimiento.xlsx (4 hojas) + CSVs por área/asignatura/curso/estudiantes
│
├── reporte_inasistencias
│   └── genera inasistencias.xlsx (8 hojas) + CSVs por programa/módulo/seguimiento/sede/cruzadas
│
├── conteo
│   └── genera conteo_estudiantes.{csv,xlsx} (Matriculados/Activos/Cancelados por prog./sede/semestre)
│
└── permanencia
    ├── GET /periodos → ventanas de fecha reales por etiqueta (colapsa "2025-2.1" en "2025-2")
    ├── GET /estudiantes?Periodo={id} por cada periodo ya iniciado (o el filtro de periodos_permanencia)
    ├── → data/raw/estudiantes_{periodo}.{csv,parquet} (uno por periodo, tras excluir EXCLUIR_PROGRAMAS)
    │     + estudiantes_historico_sin_filtrar.{csv,parquet} (sin excluir, para auditar cuánto se pierde)
    │     + estudiantes_historico.{csv,parquet} (unión filtrada)
    ├── Cohorte = término real de ingreso, a partir de Fecha_matricula (inmutable) ubicada en la
    │     ventana de /periodos — NO a partir de Periodo_label (ver nota abajo)
    ├── registra en data/raw/matricula_observaciones.{csv,parquet} (append-only, NO regenerable)
    │     qué Periodo_label tenía cada estudiante HOY, para comprobar presencia en el futuro
    │     en vez de suponerla (ver "Registro de observaciones" abajo)
    └── → data/reportes/permanencia_estudiantes.xlsx (7 hojas: resumen_periodo, matriculados_periodo,
        permanencia_cohorte, coherencia_cohorte_nivel, desercion_detalle, cohorte_estudiante,
        cobertura_observacion) + CSVs
```

### Modelo de cohortes y limitación de la API

`GET /estudiantes?Periodo={id}` **no es una foto histórica inmutable**: Q10 reescribe el
`Consecutivo_periodo` del registro de un estudiante al periodo donde renovó por última vez. Esto
se confirmó empíricamente: de 400 estudiantes marcados `Antiguo` y en semestre ≥02 en el periodo
actual (es decir, que por definición estuvieron matriculados antes), solo 9 aparecían en el
snapshot del periodo anterior y solo 2 en el snapshot de dos periodos atrás. Consultar un periodo
viejo devuelve casi lo opuesto a "quién estaba matriculado entonces": devuelve a quienes **dejaron
de renovar** después de ese periodo.

Por eso `reporte_permanencia.py` no compara snapshots por periodo entre sí. En vez de eso:
- **Cohorte** (entrada real) se calcula ubicando `Fecha_matricula` (fecha de ingreso, estable) en la
  ventana de fechas real de `/periodos` — no se infiere por mes/año.
- El `Periodo_label` bajo el que aparece hoy un estudiante se usa solo como su **estado más
  avanzado confirmado** (Q10 solo mueve esa etiqueta hacia adelante, nunca hacia atrás).
- Permanencia(Cohorte → periodo destino) = fracción de la cohorte cuyo estado actual ya alcanzó o
  superó ese periodo destino.
- Una cohorte solo se reporta si **todos** los periodos posteriores hasta el más reciente ya
  iniciado fueron extraídos (si falta uno, un desertor de esa cohorte podría estar invisible en
  el hueco); si no, queda marcada `Cohorte_incompleta` y se excluye de la matriz.
- `coherencia_cohorte_nivel` cruza la Cohorte calculada contra `Nombre_nivel` (dato independiente
  de Q10) como chequeo de salud: si la concordancia cae por debajo de ~90%, algo en `/periodos`
  no corresponde con la realidad académica (ej. un periodo que nunca se dictó).
- Los semestres transcurridos se calculan con el **orden denso** de periodos (`Orden_label`), no
  con `Ordenamiento` crudo de Q10 (que no es denso cuando un periodo se divide en sub-periodos).

**Limitación conocida — reingreso tras un hueco.** "Permanencia(Cohorte → destino) = el estado
actual del estudiante ya alcanzó ese destino" asume progresión **sin interrupciones**: si un
estudiante se ausentó un periodo y volvió más tarde (`Condicion_matricula == "Reingresante"`),
estar hoy "adelante" de un checkpoint intermedio no prueba que estuvo ahí — puede estar inflando
esa celda. En los datos actuales esto solo afecta celdas con un destino que **no** es el periodo
más reciente (para ese, "estar ahí" ya es evidencia directa, no suposición). La columna
`Base_evidencia` en `permanencia_cohorte` dice, celda por celda, si el número es `observada`
(sin suposición) o `mixta` (parte depende de ella) — junto con `Permanecen_observados` /
`Permanecen_inferidos` para ver cuánto pesa cada parte.

### Registro de observaciones de matrícula (`data/raw/matricula_observaciones.{csv,parquet}`)

Dado que Q10 no conserva historial, el proyecto construye el suyo: cada corrida de
`python main.py permanencia` **agrega** (nunca sobreescribe) una fila por estudiante con la fecha
de esa corrida y el `Periodo_label` que tenía en ese momento. Con suficientes corridas acumuladas
a lo largo del tiempo, deja de ser necesario *suponer* presencia en un periodo — se *comprueba*.

- **Es el único archivo de `data/raw/` que NO es regenerable desde la API.** Por eso está
  excluido de las reglas genéricas `*.csv`/`*.parquet` del `.gitignore` (ver las dos líneas de
  negación al final del archivo) — perderlo borra historia que no se puede recuperar.
- Un periodo solo puede llegar a `Cobertura == "confiable"` (hoja `cobertura_observacion`) si
  hubo **al menos una corrida mientras el periodo estaba vivo** (dentro de `Fecha_inicio` y
  `Fecha_fin + 60 días` de cola) y una corrida posterior que ya no agregó estudiantes nuevos
  (señal de saturación). Si esa ventana ya cerró sin ninguna corrida adentro, `Puede_ser_confiable`
  queda en `False` **para siempre** — no hay forma de recuperar esa evidencia retroactivamente.
  Los tres periodos ya cerrados (2025-2, 2026-1, 2026-2) quedaron así: `parcial`, sin ruta de
  ascenso. El primero que sí puede llegar a `confiable` es `2027-1`.
- **Cadencia requerida:** corre `python main.py permanencia` al menos una vez mientras cada
  periodo está vivo (idealmente mensual) y al menos una vez ~60 días después de que cierre. Sin
  esas corridas, el registro no aporta nada y las celdas siguen en modo inferido indefinidamente
  — el costo de no correrlo es solo un archivo inerte, no un error.
- **Sesgo residual:** el registro prueba presencia, no ausencia con certeza absoluta — un
  estudiante que renueva muy tarde a un periodo y casi de inmediato al siguiente puede no quedar
  nunca capturado con el tag intermedio, y se marcaría ausente ahí por error. Esto **subestima**
  la retención, al contrario del sesgo del método inferido (que la sobreestima). La cola de 60
  días y la cadencia mensual reducen la ventana de error a semanas, no la eliminan.

## Clasificación de estudiantes

El módulo `estudiantes` extrae el endpoint `GET /estudiantes?Periodo={id}` que proporciona datos maestros de clasificación por periodo académico:

| Dimensión | Columnas | Descripción |
|---|---|---|
| **Sede** | `Codigo_sede`, `Nombre_sede` | Sede donde estudia (BASTIDAS, INEM, BURITACA, etc.) |
| **Jornada** | `Codigo_jornada`, `Nombre_jornada` | Jornada académica |
| **Programa** | `Codigo_programa`, `Nombre_programa` | Programa tecnológico |
| **Nivel/Semestre** | `Codigo_nivel`, `Nombre_nivel` | Ej: "Semestre 01", "Semestre 02" |
| **Grupo** | `Consecutivo_grupo`, `Nombre_grupo` | Grupo de clase (puede ser null) |
| **Condición** | `Condicion_matricula` | "Nuevo" o "Antiguo" |
| **Estado** | `Estado` | "Activo" o "Cancelado" según si aparece en cancelados.parquet |
| **Calendario** | `Calendario` | 1 (regular) o 2, según listas `calendario_2.*` de `semestre.json`. Periodo 7: ambas listas vacías → todos en Calendario 1 (incluida Moda) |

Además, `Nombre_programa` se procesa con `separar_sede_programa()` (`extract_estudiantes.py:14`) que extrae `Sede` y `Nombre_programa_limpio`:
- 2 partes: `"BASTIDAS - TECNOLOGÍA EN MARKETING DIGITAL"` → sede=`BASTIDAS`, programa=`TECNOLOGÍA EN MARKETING DIGITAL`
- 3 partes: `"INEM - TARDE - TECNOLOGÍA EN GESTIÓN DE PRODUCCIÓN DE MODAS"` → sede=`INEM`, programa=`TECNOLOGÍA EN GESTIÓN DE PRODUCCIÓN DE MODAS` (la parte del medio es jornada y se ignora)
- Sin separador: el valor completo se replica en ambas columnas

Estas dimensiones se fusionan con la tabla de notas durante la consolidación, logrando un 99.4% de cobertura de clasificación.

## Mecanismo de reintentos

`request_with_retry()` en `src/utils.py`:
- Hasta 3 intentos con backoff exponencial (1s, 2s, 4s)
- Reintenta en errores de conexión, timeout y códigos 429/502/503/504
- Timeout por request: 30s

## Endpoints Q10 utilizados

| Recurso | Endpoint | Parámetros clave |
|---|---|---|
| Cursos | `GET /cursos` | `Limit`, `Offset` |
| Notas | `GET /evaluaciones/cuantitativo/notas` | `Consecutivo_curso` |
| Inasistencias | `GET /inasistencias` | `Fecha_inicio`, `Fecha_fin`, `Limit`, `Offset` |
| Matrículas canceladas | `GET /matriculas-canceladas` | `Consecutivo_periodo`, `Codigo_programa` |
| Clasificación estudiantes | `GET /estudiantes?Periodo={id}` | `Periodo` (requerido), `Sede_jornada`, `Programa`, `Curso`, `Limit`, `Offset` (opcionales) |
| Datos de estudiante | `GET /estudiantes/{codigo}` | Edad, género |
| Periodos | `GET /periodos` | `Limit`, `Offset` — da `Consecutivo`, `Nombre`, `Fecha_inicio`, `Fecha_fin`, `Ordenamiento` de cada periodo (incluye futuros aún no iniciados) |

## Tests

```bash
pytest tests/ -v    # 140 tests
```

---

Proyecto desarrollado para el análisis institucional de la Institución Universitaria de Santa Marta (USM).
