---
name: matriz-trazabilidad-pruebas
description: Genera y mantiene la matriz AC↔prueba y el reporte de cobertura por SPEC de ReservaLavadero a partir de las marcas @pytest.mark.ac. Úsalo para cerrar una SPEC, preparar evidencia o auditar huecos.
---
# Matriz AC ↔ prueba

1. Extrae los AC de cada SPEC: `grep -ho "AC-[0-9]\{3\}-[0-9]\{2\}" docs/specs/SPEC-*.md | sort -u`.
2. Extrae los AC probados: `grep -rho 'ac("AC-[0-9-]*")' backend/tests | sort -u`.
3. Corre `cd backend && pytest -q --junitxml=../docs/evidencia/junit.xml`.
4. Escribe `docs/evidencia/matriz-AC-pruebas.md`:

| SPEC | AC | Prueba(s) | Resultado | Notas |
|---|---|---|---|---|

5. Sección final "Deuda de pruebas": AC sin prueba, con motivo.
6. Resumen: AC cubiertos/total por SPEC, % global, pruebas rojas.
Regla: ningún AC se marca cubierto si su prueba no verifica el comportamiento específico del AC.
