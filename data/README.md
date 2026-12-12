# Datos

Datos de mantenimiento de una flota de palas LHD de minería subterránea, **anonimizados** y **estandarizados**.
Uso autorizado por el docente del curso DPL1056 (correo del 06-12-2026).

| Archivo | Contenido | Filas |
|---|---|---|
| `tabla_maestra_anonima.csv` | Eventos de detención (programados y no programados), enero 2024 – diciembre 2026. Separador `;`, codificación UTF-8 con BOM. | 60.895 |
| `componentes_unicos.csv` | Lista oficial de componentes (sin repetidos ni similares) con su tipo: COMPONENTE, PLAN, ACTIVIDAD o SINTOMA. | 847 |
| `diccionario_variantes.csv` | Cada forma en que se escribió un componente → componente oficial. | 3.330 |
| `catalogo_fallas_palas.csv` | Jerarquía sistema › subsistema › componente del catálogo de fallas de palas. | 503 |
| `modos_causas_falla_palas.csv` | Modos y causas de falla por componente. | 1.263 |

## Fuente y licencia
- **Fuente:** Tabla Maestra de mantenimiento de la faena (datos propios del trabajo del autor).
- **Licencia:** datos anonimizados de uso académico, autorizados por el docente. No se publican los datos originales ni la llave de equivalencias.
- **Fecha de extracción:** 10-12-2026.

## Anonimización
- Modelos de equipo → `Flota 1`, `Flota 2`, `Flota 3`; equipos → `Equipo N`; el código de detención usa `EQN`.
- Empresas responsables → `EMPRESA 1`…`EMPRESA 13` (`OPERACIONES` se mantiene; valores inválidos → `SIN RESPONSABLE`).
- En el texto libre se reemplazan empresas, personas, lugares, modelos, N° de OT y N/P por `[EMPRESA]`, `[PERSONA]`, `[LUGAR]`, `[MODELO]`, `[OT]`, `[N/P]`.
- Se quitaron las columnas originales de sistema, subsistema y componente; quedan las versiones estandarizadas (`_STD`).

## Estandarización
- Sistema y subsistema según el catálogo de palas; si no calzan, manda el subsistema (`regla_subsistema`, `sistema_corregido`).
- Componente: 3.438 variantes escritas → 847 componentes oficiales (`regla_componente`).
- `MECANICA` = plan mecánico y `ELECTRICO` = plan eléctrico.
- `MODO_FALLA` y `CAUSA_FALLA` se asignan desde `modos_causas_falla_palas.csv` según el texto del evento (`metodo_modo_causa`).

## Cómo regenerar
Los datos originales no son públicos. Cada semana se reemplaza `tabla_maestra_anonima.csv` por la versión nueva
(mismo nombre y columnas) y se hace un commit `data: actualiza tabla maestra semana NN`. El pipeline la descarga desde:
`https://raw.githubusercontent.com/sergio-tarque/dpl1056-disponibilidad-palas/main/data/tabla_maestra_anonima.csv`
