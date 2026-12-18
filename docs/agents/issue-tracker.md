# Issue tracker: GitHub

Las issues y las specs de este repo viven en GitHub Issues de `jfdg01/SavageWindRecomp`. Cada operación usa `gh`.

## Las convenciones

- **Crear una issue**: `gh issue create --title "..." --body "..."`. Un cuerpo de varias líneas va en un heredoc.
- **Leer una issue**: `gh issue view <number> --json number,title,body,labels,comments`. Una issue se lee entera, con el cuerpo y todos sus comentarios: los informes de los experimentos viven en los comentarios. `gh issue view` sin `--json comments` ni `--comments` enseña solo el cuerpo.
- **Listar issues**: `gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'`, con los filtros `--label` y `--state` que toquen.
- **Hacer una issue sub-issue de un padre**: `gh issue create --parent <parent> ...`, o después `gh issue edit <parent> --add-sub-issue <child>` (`gh` 2.94+). Con un `gh` más viejo: `gh api --method POST repos/<owner>/<repo>/issues/<parent>/sub_issues -F sub_issue_id=<child-db-id>`, con el id de base de datos, como en **Bloqueo**. Sin sub-issues, el cuerpo del hijo empieza con `Part of #<parent>`.
- **Comentar una issue**: `gh issue comment <number> --body "..."`
- **Poner o quitar etiquetas**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`
- **Cerrar**: `gh issue close <number> --comment "..."`

`gh` saca el repo de `git remote -v` dentro de un clon. Un fork tiene también el remoto `upstream`: pasa `-R jfdg01/SavageWindRecomp` cuando `gh` pregunta o elige upstream.

## Las pull requests como entrada de triage

**PRs as a request surface: no.** _(`yes` si este repo trata las PRs externas como peticiones; `/triage` lee este flag.)_

Con `yes`, las PRs pasan por las mismas etiquetas y estados que las issues, con los comandos `gh pr`:

- **Leer una PR**: `gh pr view <number> --comments`, y `gh pr diff <number>` para el diff.
- **Listar las PRs externas para triage**: `gh api --paginate 'repos/{owner}/{repo}/pulls?state=open' --jq '.[] | select(.author_association | IN("OWNER","MEMBER","COLLABORATOR") | not) | {number, title, author: .user.login, author_association, labels: [.labels[].name]}'`.
- **Comentar, etiquetar o cerrar**: `gh pr comment`, `gh pr edit --add-label`/`--remove-label`, `gh pr close`.

GitHub comparte la numeración entre issues y PRs, así que un `#42` puede ser cualquiera de las dos: prueba `gh pr view 42`, y después `gh issue view 42`.

## Cuando una skill dice "publish to the issue tracker"

Crea una issue de GitHub.

## Cuando una skill dice "fetch the relevant ticket"

Léela como en **Leer una issue**.

## Las operaciones de wayfinding

Las usa `/wayfinder`. El **mapa** es una sola issue, con issues **hijas** como tickets.

- **Mapa**: una issue con la etiqueta `wayfinder:map`, con el cuerpo Notes / Decisions-so-far / Fog. `gh issue create --label wayfinder:map`.
- **Ticket hijo**: una issue enlazada al mapa como sub-issue de GitHub (ver **Hacer una issue sub-issue de un padre**). Sin sub-issues, el hijo entra en una lista de tareas del cuerpo del mapa, y su cuerpo empieza con `Part of #<map>`. Etiquetas: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Un ticket reclamado se asigna a quien lo lleva.
- **Bloqueo**: las **dependencias nativas** de GitHub, visibles en la web. Añade una arista con `gh api --method POST repos/<owner>/<repo>/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`. `<blocker-db-id>` es el **id de base de datos** del bloqueador (`gh api repos/<owner>/<repo>/issues/<n> --jq .id`), _no_ el `#number` ni el `node_id`. GitHub da `issue_dependencies_summary.blocked_by`: solo los bloqueadores abiertos, la puerta real. Sin dependencias, el cuerpo del hijo empieza con una línea `Blocked by: #<n>, #<n>`. Un ticket queda libre cuando cada bloqueador está cerrado.
- **Consulta de la frontera**: lista los hijos abiertos del mapa (`gh issue list --state open`, dentro de sus sub-issues o su lista de tareas). Quita los que tienen un bloqueador abierto (`issue_dependencies_summary.blocked_by > 0`, o una issue abierta en la línea `Blocked by`) o un asignado. Gana el primero en el orden del mapa.
- **Reclamar**: `gh issue edit <n> --add-assignee @me`, la primera escritura de la sesión.
- **Resolver**: `gh issue comment <n> --body "<answer>"`, después `gh issue close <n>`, y después un puntero de contexto (resumen y enlace) al final de Decisions-so-far del mapa.
