#!/usr/bin/env bash
# Lanzador del Mapa de Calor WiFi-CSI en Tiempo Real (Dual-RX -> TrainableCNN -> Mosquitto -> SQLite -> SSE)
#
# Uso:
#   bash tools/iniciar_mapa_calor_vivo.sh replay   # Prueba/demo en vivo reproduciendo las 11 sesiones fisicas reales
#   bash tools/iniciar_mapa_calor_vivo.sh uart     # Modo hardware en vivo (conectar RX-01 y RX-02 por USB)
set -euo pipefail

MODE="${1:-replay}"
PORT="${2:-8790}"
LAYOUT="${3:-}"
REPO="/home/alan-monar/tesis-wifi-csi-hibrido"

if [ "$MODE" != "replay" ] && [ "$MODE" != "uart" ]; then
  echo "Uso: $0 [replay|uart] [puerto=8790] [3zonas|4zonas]" >&2
  exit 2
fi
if [ -z "$LAYOUT" ]; then
  if [ "$MODE" = "uart" ]; then LAYOUT="3zonas"; else LAYOUT="4zonas"; fi
fi

echo "=== Iniciando Mapa de Calor WiFi-CSI en Vivo ==="
echo "Modo   : $MODE | Layout: $LAYOUT"
echo "URL    : http://127.0.0.1:${PORT}/"
echo "MQTT   : 127.0.0.1:1883 (topicos mipyme/piloto_riobamba/...)"
if [ "$MODE" = "uart" ]; then
  if command -v nmcli >/dev/null 2>&1; then
    ACTIVE_AP="$(nmcli -t -f NAME connection show --active 2>/dev/null | grep -x 'TESIS-CSI-AP' || true)"
    if [ -z "$ACTIVE_AP" ]; then
      echo "Activando hotspot local TESIS-CSI-AP (canal 11, 20 MHz)..."
      nmcli connection up TESIS-CSI-AP >/dev/null 2>&1 || echo "Aviso: activa manualmente TESIS-CSI-AP con: nmcli connection up TESIS-CSI-AP"
    fi
  fi
  echo "Placas : esperando RX-01 (5C93199744) y RX-02 (5C93200689) en /dev/serial/by-id/ (sin reset RTS/DTR)"
fi
echo "Pulsa Ctrl+C para detener."
echo ""

exec python3 "${REPO}/tools/servicio_tiempo_real_csi.py" \
  --source "$MODE" \
  --layout "$LAYOUT" \
  --port "$PORT"
