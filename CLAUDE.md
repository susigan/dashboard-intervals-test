# Regras deste repositório (leia antes de alterar qualquer coisa)

## Fonte da verdade / BACKUP

- **Repositório oficial:** https://github.com/susigan/dashboard-intervals-test
- **Cópia local (backup) do dono:** `C:\Users\user\Downloads\Dashboard-intervals-test`
- Toda alteração no dashboard — feita por uma pessoa, pelo Claude ou por outro chat —
  **deve ser feita neste repositório** (`susigan/dashboard-intervals-test`).
  Não crie cópias paralelas em outros repositórios.
- A pasta local é um clone deste repositório. Para atualizá-la, rode `git pull`
  dentro dela. Não edite arquivos lá sem depois fazer commit/push para cá,
  senão a mudança fica só na máquina e os outros chats não a veem.
- **Atualização automática da cópia local:** `scripts/atualizar_backup.ps1`
  (agendado no Windows a cada 3 semanas) confere se a pasta está igual à `main`
  do GitHub. Se estiver atrasada, pergunta ao usuário se quer atualizar; se ele
  responder "Não", na verificação seguinte (3 semanas depois) atualiza sozinho.
  Por isso: **mudanças só valem para o backup depois de entrarem na `main`.**

## Registro de mudanças (para outros chats saberem o que foi feito)

- Toda mudança relevante deve ganhar uma linha em `CHANGELOG.md`
  (data, o que mudou, branch/PR), **no mesmo commit da mudança**.
- Antes de começar a trabalhar, leia o `CHANGELOG.md` e o `git log` recente
  para saber o que já foi feito.
