@AGENTS.md

## El fork

Este repo se trabaja como un repo propio, y este archivo gana a "Commits and PRs" de `AGENTS.md` y a `CONTRIBUTING.md`. Un cambio entra en `test` de `jfdg01/SavageWindRecomp` con la skill `flujo-git`, que lo llama `main`. El trabajo se diseña para este fork: una PR a upstream no se propone, no se escribe y no cuenta como razón. El dueño decide cuándo hay una.

Un doc del fork va en `fork/`. Un MD de upstream, como `AGENTS.md` o los de `docs/`, se queda como llega: una edición trae conflictos en cada sincronización.

La suite corre en segundo plano y en silencio: la salida va a un archivo de `build/`, y lees solo los fallos.

## Agent skills

### Issue tracker

Las issues viven en GitHub Issues de jfdg01/SavageWindRecomp, con `gh`. Ver `fork/agents/issue-tracker.md`.

### Triage labels

Las cinco etiquetas por defecto, con el mismo nombre que su rol. Ver `fork/agents/triage-labels.md`.

### Domain docs

Un solo contexto: `fork/GLOSSARY.md` y `docs/adr/`. Los ADR van en `docs/adr/` porque `claude-setup comentarios` los busca ahí. Ver `fork/agents/domain.md`.

### Hallazgos

Antes de investigar un tema, lee su doc en `fork/research/`, y los de upstream en `docs/research/`. En una carpeta, como `fork/research/carga/`, empieza por su `README.md` y lee solo el archivo de tu pregunta.

### Experimentos

Una medida que compara dos versiones sigue `fork/agents/experimentos.md`.
