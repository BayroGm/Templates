# Agentes de Copilot para templates-ci

Hay un **prompt madre** con todo el contexto del repo y **un agente por equipo**.

| Archivo | Para qué |
|---|---|
| `.github/copilot-instructions.md` | Prompt madre. Copilot lo carga solo en cada conversación dentro de este repo: cómo funciona `cicd.py` hoy, el diseño nuevo, seguridad, rutas rotas, reglas y formato de respuesta. |
| `.github/agents/templates-desarrollo.agent.md` | Equipo que agrega cosas: clasificar el pedido, revisar si ya existe, pasos para integrarlo y recetas. |
| `.github/agents/templates-soporte.agent.md` | Equipo que atiende fallas: árbol de diagnóstico, cómo corregir sin afectar a otros, flujos y aviso de incidentes. |
| `.github/agents/templates-admin.agent.md` | Administración: qué cambió, revisión de MRs, dueños y estados, riesgos y reportes. |
| `.github/agents/templates-mlops.agent.md` | MLOps: qué existe hoy para Vertex/Composer, cómo clasificar pedidos de ML, pasos y buenas prácticas. |

## Cómo usarlos (VS Code)

1. Abre el repo templates-ci en VS Code con GitHub Copilot Chat.
2. En el chat, abre el selector de agentes (donde dice *Agent* / *Ask*) y elige el de tu equipo, por ejemplo **templates-desarrollo**.
3. Pregunta en lenguaje normal: *"Necesito agregar Go como tecnología de build"*, *"Falló Assembling con Framework/Tecnología no encontrada"*, *"¿Qué cambió en templates el último mes?"*.

El agente responde con: sistema (actual o diseño nuevo), lo que entendió, clasificación, pasos con archivos exactos, cómo probar, ✅ hacer, ❌ no hacer y qué revisar si falla.

> En otros IDEs, o si tu versión de Copilot no muestra agentes personalizados, el prompt madre se aplica igual. Puedes pegar el contenido del agente de tu equipo al inicio de la conversación.

## Mantenerlos al día

- **Cuando se agrega o arregla algo** (un `TEC_BUILD`, un `type`, una ruta rota corregida), actualiza la sección correspondiente del prompt madre (3.2, 3.5 o 3.7) en el mismo MR.
- **Cuando se implemente el diseño nuevo** (`catalog/` y `generator/`), el agente lo detecta solo. Aun así, conviene recortar la sección 3 cuando el sistema actual ya no se use.
- Los prompts no deben contener secretos ni valores reales de credenciales; solo nombres de variables.
- Dueño sugerido de estos archivos: equipo de soporte.
