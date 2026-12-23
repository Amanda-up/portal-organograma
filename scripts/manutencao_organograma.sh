#!/usr/bin/env bash
# Guia operacional do Portal Organograma (Ubuntu / systemd)
# Executar: bash manutencao_organograma.sh
# Somente consultas e validacao de logrotate em modo debug; nao altera dados.
# O usuario deve ter sudo para consultar o journal e validar a rotacao.
set -u
BASE=/opt/portal-organograma
SERVICO=portal-organograma-sync.service
TIMER=portal-organograma-sync.timer
LOG="$BASE/logs/sincronizacao.log"
ROTACAO=/etc/logrotate.d/portal-organograma-sync

mostrar_menu() {
  cat <<'MENU'
=== Manutencao do Portal Organograma ===
1) Proximas execucoes do agendamento
2) Status do timer
3) Status do servico de sincronizacao
4) Ultimas 50 linhas do log de sincronizacao
5) Ultimos 50 registros do journal
6) Erros do journal (historico)
7) Validar rotacao de logs (simulacao)
8) Status do portal web
9) Conferir configuracao do timer e do servico
0) Sair
MENU
}

while true; do
  mostrar_menu
  read -r -p 'Escolha uma opcao: ' opcao || exit 0
  case "$opcao" in
    1) systemctl list-timers --all "$TIMER" ;;
    2) systemctl status "$TIMER" --no-pager -l || true
       systemctl is-enabled "$TIMER" || true ;;
    3) systemctl status "$SERVICO" --no-pager -l || true ;;
    4) if [[ -f "$LOG" ]]; then tail -n 50 "$LOG"; else echo "Log ainda nao existe: $LOG"; fi ;;
    5) sudo journalctl -u "$SERVICO" -n 50 --no-pager -l ;;
    6) sudo journalctl -u "$SERVICO" -p err --no-pager -l ;;
    7) sudo logrotate -d "$ROTACAO" ;;
    8) systemctl status portal-organograma.service --no-pager -l || true ;;
    9) sudo systemctl cat "$TIMER" "$SERVICO" ;;
    0) exit 0 ;;
    *) echo 'Opcao invalida.' ;;
  esac
  echo
  read -r -p 'Pressione Enter para voltar ao menu...' _ || exit 0
done

# REFERENCIA PARA MANUTENCAO MANUAL (executar no terminal, se necessario)
# Agendamento: 00h, 06h, 12h e 18h, horario local do servidor.
# Conferir fuso: timedatectl
# Recarregar unidades apos editar arquivos .service ou .timer:
#   sudo systemctl daemon-reload
# Ativar timer no boot e agora:
#   sudo systemctl enable --now portal-organograma-sync.timer
# Desativar agendamento (nao cancela uma sincronizacao ja em execucao):
#   sudo systemctl disable --now portal-organograma-sync.timer
# Executar sincronizacao MANUAL (grava no PostgreSQL, como a rotina automatica):
#   sudo systemctl start portal-organograma-sync.service
# Conferir resultado apos a execucao:
#   sudo systemctl status portal-organograma-sync.service --no-pager -l
#   sudo journalctl -u portal-organograma-sync.service -n 50 --no-pager -l
#   tail -n 50 /opt/portal-organograma/logs/sincronizacao.log
# Procurar erros recentes (ultimas 24 horas):
#   sudo journalctl -u portal-organograma-sync.service -p err --since '24 hours ago' --no-pager -l
# Validar arquivos systemd apos edicao:
#   sudo systemd-analyze verify /etc/systemd/system/portal-organograma-sync.service /etc/systemd/system/portal-organograma-sync.timer
# Limpar estado de falha apos diagnosticar e corrigir (nao apaga o journal):
#   sudo systemctl reset-failed portal-organograma-sync.service
# Servico oneshot: inactive (dead) apos sucesso e normal; CODIGO=0 no journal indica sucesso.
# Falhas antigas permanecem no journal. Nao apagar logs para diagnosticar.
# Rotacao: semanal, 12 arquivos, compressao, su cipa cipa, copytruncate.
# O modo -d do logrotate apenas simula; nao forcar rotacao sem necessidade.
# Nao alterar o servico portal-organograma.service nem /opt/elegecipa para esta manutencao.
