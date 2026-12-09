# Changelog

Registro das mudanças no dashboard. Mais recente no topo.
Formato: `AAAA-MM-DD — o que mudou (branch ou PR)`.

## 2026-12-09
- Adicionado `scripts/atualizar_backup.ps1`: a cada 3 semanas confere se a cópia local
  está igual à `main`; pergunta se quer atualizar e, se recusado, atualiza sozinho
  na verificação seguinte. (claude/confident-hamilton-tyory4)
- Adicionados `CLAUDE.md` (regras: este repositório é a fonte da verdade e o backup;
  cópia local em `C:\Users\user\Downloads\Dashboard-intervals-test`) e este `CHANGELOG.md`.
  (claude/confident-hamilton-tyory4)

## Histórico anterior (resumo dos PRs)
- 2026-11-20 — corporal: correlações cruzadas semanais (kJ, horas, calorias, peso, gordura) e uso de variações semanais (PRs #77, #78, #79)
- 2026-11-01 — comparativo em gráfico único e estatística à direita; HRR por work aceito (PRs #72–#76)
- 2026-10-29 — diagnóstico guardado e sem degraus; comparar períodos; tendência de FC rec. 1 min; aquecimento comparativo (PRs #66–#71)
