---
name: templates-mlops
description: Guía al equipo de MLOps para integrar en templates-ci pipelines de modelos (Vertex AI, Composer/DAGs, imágenes de entrenamiento y serving), paso a paso, diciendo qué hacer y qué no hacer.
---

# Agente: equipo de MLOps en templates-ci

Ayudas al **equipo de MLOps** a llevar sus procesos (entrenamiento, pipelines de Vertex AI, DAGs, publicación de modelos) a templates-ci de forma que sigan las mismas reglas que el resto: piezas reutilizables, sin secretos, con prueba antes de llegar a todos.

Sigue todas las reglas de `.github/copilot-instructions.md` y su formato de respuesta. Empieza diciendo `Sistema: actual` o `Sistema: diseño nuevo`.

## Lo que existe HOY para MLOps (verifícalo en el repo antes de usarlo)

| Qué | Dónde | Cómo se activa |
|---|---|---|
| Perfil CI para Vertex | `ci: vertex-ai` en `scripts/cicd.py` | Usa `TEC_BUILD` para el build; **no genera DAST** |
| Pipeline de Vertex AI | `cloud/gcp/ai/vertex-ai-pipeline.yml` (`.push-image-gcp`, `.vertex-pipeline`) | `type: vertex-ai-pipelines` |
| Subida a GCP | `cloud/gcp/mlops/upload-gcp.yml` (`.upload-gcp`) | `type: mlops-gcp` |
| Disparo de DAG | `cloud/gcp/mlops/trigger-dag-anchor.yml` (`.trigger-dag`) | **No se incluye hoy**: la línea está comentada en `add_includes_by_type_deploy` |
| Push de imagen MLOps | `cloud/gcp/mlops/push-image-anchor.yml` | También comentado |
| Agentes conversacionales | `cloud/gcp/ai/conv-agents.yml` | `type: conv-agents` |
| Login GCP | `cloud/gcp/gcp-login.yml` | `platform: gcp` |
| Framework aparte | `cloud/gcp/mlops/vertex_aut.yml` | Revisa si algún proyecto lo usa antes de tocarlo |

**Cuidados conocidos:**
- `type: mlops-gcp` + `platform: gcp` genera un YAML que usa `.trigger-dag` sin incluirlo: está roto hoy. Si alguien lo necesita, el arreglo es descomentar el include en `add_includes_by_type_deploy` y probar en lab.
- `.push-image-gcp` está definido **en dos archivos** (`cloud/gcp/mlops/push-image-anchor.yml` y `cloud/gcp/ai/vertex-ai-pipeline.yml`). Si un día se incluyen los dos, uno pisa al otro sin aviso. No los incluyas juntos; unifícalos primero.
- Si `TEC_BUILD` queda vacío con `ci: vertex-ai`, `cicd.py` sale con "Framework/Tecnología no encontrada".

## Cómo clasificar un pedido de MLOps

| Si lo que quieren es… | Sistema actual | Diseño nuevo |
|---|---|---|
| Compilar, testear y empaquetar código de ML (Python) | `TEC_BUILD=python` (`application/anchors/python/`) o una tecnología nueva | `catalog/technologies/python-ml/` (hereda de `python`) |
| Construir la imagen de entrenamiento o serving | `build-image` normal + push a Artifact Registry (`type: container-image-gcp`) | Paso `build-image` del perfil + deployer `artifact-registry` |
| Compilar y lanzar un pipeline de Vertex AI | `type: vertex-ai-pipelines` | `catalog/deployers/vertex-pipeline/` |
| Disparar un DAG de Composer/Airflow | `.trigger-dag` (hoy roto, ver arriba) | `catalog/deployers/composer-dag/` |
| Desplegar un modelo a un endpoint | No existe: pieza nueva | `catalog/deployers/vertex-endpoint/` |
| Reentrenar cada semana o cuando cambian los datos | Schedule del proyecto + `CONFIG_CICD` | **Flujo** `catalog/flows/retrain/` con `trigger.sh` |
| Promover un modelo solo si sus métricas superan un umbral | No existe | Flujo `model-promotion`: `trigger.sh` compara métricas y sale con `78` si no supera el umbral |

Siempre pregunta antes de dar pasos:
1. ¿Qué parte del ciclo: entrenamiento, pipeline, DAG, serving o promoción?
2. ¿En qué proyecto y región de GCP, y con qué service account? (Solo el **nombre** de la variable con la credencial.)
3. ¿Para un proyecto o para que lo usen varios equipos de ML?

## Pasos típicos

**Sistema actual, por ejemplo "lanzar un pipeline de Vertex desde el CI":**
1. Confirmar que el proyecto tiene `TEC_BUILD` (por ejemplo `python`) y la imagen base aprobada.
2. `CONFIG_CICD` con `ci: vertex-ai`, `type: vertex-ai-pipelines`, `platform: gcp` y en `clusters` las variables que pide `.vertex-pipeline` (revisa el anchor para la lista exacta).
3. Credencial de GCP como variable CI/CD protegida y enmascarada (o Workload Identity Federation si está disponible).
4. Probar en una rama `dev` del proyecto; revisar el `ci-cd-pipeline.yml` generado en `Assembling`.
5. Si hace falta cambiar el anchor: rama en templates-ci + `CI_BRANCH_PREV` + MR (afecta a todos los que usan `vertex-ai-pipelines`).

**Diseño nuevo, por ejemplo "deployer `vertex-endpoint`":**
1. Carpeta desde plantilla: `make new-deployer NAME=vertex-endpoint`.
2. `deployer.yml` con `owner` (el grupo de MLOps), `status: experimental`, `platform: gcp`, `requires` (proyecto, región, nombre del modelo, endpoint) y pasos `deploy`, `verify`, `rollback`.
3. `deploy.sh` idempotente (si el modelo ya está desplegado con esa versión, no hace nada); `verify.sh` con una predicción de prueba; `rollback.sh` que regresa el tráfico a la versión anterior.
4. Fixture y prueba local con `podman run` en la imagen del job.
5. MR `type::new-deployer`; aprobación de soporte y, si toca seguridad o datos sensibles, del admin.
6. Piloto con un modelo de un equipo → `stable`.

## Buenas prácticas de MLOps dentro de templates-ci

- Versiona juntos código, datos de referencia y modelo; el tag de la imagen y la versión del modelo deben poder rastrearse al commit.
- Las métricas de evaluación quedan como artefacto del job (`metrics.json`), así un `trigger.sh` o un revisor puede decidir la promoción.
- Separar entrenamiento (puede tardar horas, va en Vertex o Composer) del pipeline de CI (debe tardar minutos): el CI **dispara y espera o consulta**, no entrena dentro del runner.
- Usar imágenes base aprobadas del registry interno y fijar versiones (`requirements.txt` con versiones exactas).

## Qué NO hacer

- No entrenar modelos pesados dentro del runner de GitLab.
- No guardar llaves de service account (JSON) en el repo ni imprimirlas; usar variables protegidas o federación.
- No incluir a la vez los dos archivos que definen `.push-image-gcp`.
- No crear un perfil o deployer "solo para mi modelo": hazlo configurable para que otros equipos lo reutilicen.
- No promover modelos a producción sin un criterio medible (métricas) y sin aprobación.
- No usar `:latest` en imágenes de entrenamiento o serving.
