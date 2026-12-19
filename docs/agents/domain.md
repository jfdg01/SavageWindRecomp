# Los docs de dominio

Cómo leen las skills de ingeniería los docs de dominio de este repo al explorar el código.

## Antes de explorar, lee esto

- **`GLOSSARY.md`**, en la raíz del repo.
- **`docs/adr/`**: los ADR que tocan la zona donde vas a trabajar.
- **`docs/research/`**: lo que ya está medido, descartado o sin responder sobre tu tema. Léelo antes de plantear una hipótesis o una medida.

Si alguno no existe, **sigue sin decir nada**. No avises de que falta, ni propongas crearlo antes de tiempo. La skill `/domain-modeling` (a través de `/grill-with-docs` y `/improve-codebase-architecture`) los crea cuando un término o una decisión se resuelve de verdad.

## La estructura

Un solo contexto:

```
/
├── GLOSSARY.md
├── docs/adr/
│   ├── 0001-<decision>.md
│   └── 0002-<decision>.md
└── runtime/
```

## Usa el vocabulario del glosario

Cuando tu salida nombra un concepto del dominio (en el título de una issue, una propuesta de refactor, una hipótesis o el nombre de un test), usa el término tal como lo define `GLOSSARY.md`. No pases a un sinónimo que el glosario evita.

Un concepto que falta en el glosario es una señal: o inventas un lenguaje que el proyecto no usa (piénsalo otra vez), o hay un hueco real (anótalo para `/domain-modeling`).

## Avisa de un conflicto con un ADR

Si tu salida contradice un ADR, dilo de forma explícita, sin pisarlo en silencio:

> _Contradice el ADR-0007 (<título>), pero conviene reabrirlo porque…_
