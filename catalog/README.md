# Catálogo de Templates CI (generador v2, fase 1)

El job `Assembling` ya no arma el pipeline con las cadenas de `if/elif` de `scripts/cicd.py`:
ahora **`generator/cicd.py` lee estas carpetas**. El pipeline que sale es **el mismo**: mismos
stages, mismos nombres de jobs, mismos scripts y anchors, mismos tokens y variables. Lo comprueba
`generator/tests/parity.py` con 251 combinaciones.

Lo único nuevo que ve un proyecto es el **log**:
- `Assembling` muestra el logo de DevSecOps, la versión (`generator/VERSION`), la ref de templates
  y secciones colapsables: configuración, etapa CI, etapa CD, resumen y el YAML generado con los valores sensibles ocultos.
- Los jobs que **escribe el generador** (deploy, delete, rollback, blue-green, IaC, check-cd,
  rollout-assembler, revision-config-json) abren con el logo y la versión. Cada paso (login,
  despliegue, post-despliegue, rollout) va en su propia sección, y al final dicen ✔ o ✖. Con `DSO_LOG_DECORATION=false` se apaga.

## Estructura

| Carpeta | Qué es | Se elige con |
|---|---|---|
| `profiles/<ci>.yml` | Qué includes y jobs de CI lleva cada valor de `ci` | `ci` en CONFIG_CICD |
| `technologies/<tec>/technology.yml` | Includes de build/test/deploy-artifacts (`_mvn`, `_npm` y `_pnpm` son bases con `extends`) | `TEC_BUILD` |
| `deployers/<type>/deployer.yml` + `*.snip` | Includes y fragmentos de deploy, delete, rollback, vanity y rollout | `type` |
| `platforms/<platform>/platform.yml` + `*.snip` | Runner, includes y fragmentos de login, after e identify | `platform` |
| `scanners/scanners.yml` | Archivos de cada escaneo y los `no-scanning-*` | `APPLY_*` |
| `core/general-jobs.yml` | Includes comunes de los perfiles que construyen | (siempre) |
| `core/snippets/*.snip` | Fragmentos por defecto cuando la pieza no define uno | (siempre) |
| `hooks/<nombre>/hook.yml` | Algo que se agrega a todos los jobs (hoy: diagnóstico con IA al fallar) | su variable `enabled_by` |

Un `.snip` es texto YAML que se pega **tal cual** en el pipeline generado, con la misma
indentación que tenía en `scripts/cicd.py`. No cambies la indentación.

Cada manifiesto tiene `name` (igual al nombre de la carpeta o archivo), `owner` y `status`
(`experimental`, `stable` o `deprecated`, este último con `replaced_by`). El resumen de `Assembling` lista las piezas
usadas y avisa si alguna es experimental o deprecated.

> `owner: equipo-soporte` es provisional en todas las piezas: falta asignar el dueño real de cada una (y `equipo-seguridad` en scanners).

## Agregar algo (ejemplos)

- **Tecnología nueva** `go`: crear `technologies/go/technology.yml` con `name`, `owner`, `status` y
  `includes` (los anchors `.build-go`, `.unit-test-go` y `.deploy-go` deben existir en esos includes).
- **Deployer nuevo**: crear `deployers/<type>/deployer.yml` con `includes` y `scripts.deploy`:
  ```yaml
  scripts:
    deploy:
      any: deploy.snip        # cualquier plataforma
      # "*": deploy.snip      # cualquier plataforma distinta de NA
      # NA: deploy-na.snip    # solo platform NA
      # gcp: deploy-gcp.snip  # una plataforma concreta (gana sobre "*" y any)
    delete: delete.snip
    rollback: rollback.snip
  behavior:                   # opcional
    deploy_job: trigger                 # el job de deploy dispara otro proyecto
    deploy_rules: yaml-directory-changes
    multijob_rules: storage-dir-changes
    deploy_without_platform: true       # genera deploy aunque platform sea NA
    rollback_job: false                 # no genera rollback
    dynamic_rollout: true               # agrega el rollout dinámico (rollout.snip)
  ```
- **Plataforma nueva**: `platforms/<p>/platform.yml` con `runner_tag`, `includes` y `scripts`
  (`login`, `after`, `identify`, `deploy_extra`).

Después de cualquier cambio:

```
python generator/tests/parity.py
```

Si agregas una pieza nueva, la paridad no cambia: solo cambia el pipeline de quien la use.
Para probar la pieza nueva, en un proyecto de lab pon `CI_BRANCH_PREV=<tu-rama>`.

## Hooks (algo que se le agrega a todos los jobs)

Un hook vive en `hooks/<nombre>/hook.yml` y está **apagado** hasta que su variable `enabled_by`
vale `true`. Apagado, el pipeline queda igual (la prueba de paridad lo comprueba). Hoy hay uno:

### `ai-diagnostics` (experimental): diagnóstico con IA cuando un job falla

- **Prender:** `APPLY_AI_DIAGNOSTICS=true` en el proyecto o en el grupo. También hace falta
  `AI_API_TOKEN` como variable **protegida y enmascarada** del grupo; sin ella el hook solo dice "Falta la variable AI_API_TOKEN".
- **Qué hace:** si el job falla, el `after_script` de `.ai-diagnostics` (`/general/gitlab/ai-diagnostics.yml`):
  1. baja el log del job y se queda con los últimos 24 KB;
  2. oculta tokens, contraseñas, `--token=` y JWT;
  3. lo manda a `AI_URL` y escribe el diagnóstico en el mismo log: resumen, causa probable, evidencia y solución.

  Si el job terminó bien, solo imprime una línea.
- **Dónde se aplica:**
  - jobs que escribe el generador: en su `after_script`, después del ✔/✖;
  - el resto del pipeline hijo (y `pipe-rollback.yml` y `pipe-bluegreen-*.yml`): con `default.after_script`;
  - **no** se aplica a jobs que ya traen su propio `after_script`, porque GitLab no los mezcla. Por ejemplo `dast-appscan`, que corre en PowerShell, queda igual.
- `AI_URL` y `AI_MODEL` salen del `hook.yml` como variables globales del pipeline hijo. Una variable de proyecto o grupo con el mismo nombre tiene prioridad.
- **Pendiente de probar en el lab:**
  - que `CI_JOB_TOKEN` pueda leer el log del propio job (`/jobs/:id/trace`);
  - que el runner llegue a `AI_URL`;
  - que CI Lint acepte el `default.after_script` junto a los jobs `trigger`.

Para un hook nuevo: copia la carpeta, cambia `name`, `enabled_by`, `includes`, `after_script` y
(si hace falta) `variables`, y corre la prueba de paridad.

## Apagado y respaldo

- `DSO_GENERATOR=legacy` (variable de proyecto o de grupo): `Assembling` usa `scripts/cicd.py` como antes.
- Si `generator/` o `catalog/` no se pueden descargar, o el generador v2 tiene un error interno
  (código 70), `generator/bootstrap.sh` usa `scripts/cicd.py` automáticamente.
- `DSO_SHADOW=true`: además corre el generador anterior y dice en el log si el pipeline es idéntico.
- Los errores de configuración (`TEC_BUILD` faltante, JSON inválido, iOS sin credenciales) siguen
  fallando con código 1, igual que antes, ahora con una caja que dice qué revisar.

## Comportamientos que se conservaron tal cual (para decidir después)

La migración no corrige nada, para que ningún pipeline cambie. Estos son los puntos raros que
venían del generador anterior y siguen igual:

1. **multi-job secuencial con varios anchors**: los `needs` del anchor anterior quedan pegados en una sola línea, y el YAML es inválido.
2. **Rollback de `newapp`**: la indentación del fragmento rompe `pipe-rollback.yml`.
3. **Dos entradas de CONFIG_CICD para la misma rama**, o una rama `deploy-ft` que es subcadena de otra: el CI se agrega dos veces (`include` duplicado).
4. **Valores con `: ` dentro de un cluster** (por ejemplo `EXTRA: "a: b"`): se escriben sin comillas y rompen el YAML.
5. **Includes que no existen** en templates-ci: `application/anchors/ios/ios-anchors.yml` (type `ios`) y `cloud/gcp/data-processing/dataflow.yml` (type `dataflow`).
6. **Referencias a anchors que no existen**: `.trigger-dag` y `.oc-identify-bg` (el include `oc-identify-bg.yml` no define ese job).
7. **`ci: tag-image`** abre el bloque `include` con un `- project:` sin `file`.
8. **multi-job-v2** intenta comentar el login con `#`, pero el `#` queda en una línea vacía y el login completo sí se ejecuta.
9. **`flag_dast`** pasa de una entrada de CONFIG_CICD a la siguiente; **el CD usa la primera entrada** que coincide con la rama.
10. **`ci not in ("cicd-no-scan")`** era una comparación de subcadena. Hoy solo afecta a `cicd-no-scan` (`vulnerability_check: false` en su perfil).
11. Un **`ci` desconocido** en una rama exacta solo agrega `prepare` (+ project-factory) (`profiles/_default.yml`).

`generator/tests/parity.py` marca los casos 1 a 4 como "scripts/cicd.py ya genera YAML inválido".
