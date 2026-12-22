#!/usr/bin/env bash
# Lanzador del Mapa de Calor WiFi-CSI en Tiempo Real (Dual/Triple-RX -> TrainableCNN -> Mosquitto -> SQLite -> SSE)
#
# Uso:
#   bash tools/iniciar_mapa_calor_vivo.sh replay             # Prueba/demo en vivo reproduciendo las 11 sesiones fisicas reales
#   bash tools/iniciar_mapa_calor_vivo.sh uart               # Modo hardware en vivo (auto-detecta 2 RX o 3 RX si RX-03 esta conectado)
#   bash tools/iniciar_mapa_calor_vivo.sh uart 8790 3zonas 3 # Modo Triple-RX (3 zonas)
#   bash tools/iniciar_mapa_calor_vivo.sh uart 8790 grid6 3  # Modo Triple-RX cuadrícula continua de 6 puntos (x, y)
set -euo pipefail

MODE="${1:-replay}"
PORT="${2:-8790}"
LAYOUT="${3:-}"
RECEIVERS="${4:-}"
REPO="/home/alan-monar/tesis-wifi-csi-hibrido"

if [ "$MODE" != "replay" ] && [ "$MODE" != "uart" ]; then
  echo "Uso: $0 [replay|uart] [puerto=8790] [3zonas|4zonas|grid6] [2|3|4]" >&2
  exit 2
fi
if [ -z "$LAYOUT" ]; then
  if [ "$MODE" = "uart" ]; then LAYOUT="3zonas"; else LAYOUT="4zonas"; fi
fi
if [ -z "$RECEIVERS" ]; then
  if [ "$MODE" = "uart" ] && ls /dev/serial/by-id/ 2>/dev/null | grep -q '5C93201312'; then
    RECEIVERS="3"
  else
    RECEIVERS="2"
  fi
fi

echo "=== Iniciando Mapa de Calor WiFi-CSI en Vivo ==="
echo "Modo   : $MODE | Layout: $LAYOUT | Receptores: ${RECEIVERS} RX"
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
  if [ "$RECEIVERS" = "3" ]; then
    echo "Placas : esperando RX-01 (5C93199744), RX-02 (5C93200689) por USB y RX-03 (5C93201312) por USB o Wi-Fi UDP:5503"
  else
    echo "Placas : esperando RX-01 (5C93199744) y RX-02 (5C93200689) en /dev/serial/by-id/ (sin reset RTS/DTR)"
  fi
fi
echo "Pulsa Ctrl+C para detener."
echo ""

exec python3 "${REPO}/tools/servicio_tiempo_real_csi.py" \
  --source "$MODE" \
  --layout "$LAYOUT" \
  --receivers "$RECEIVERS" \
  --port "$PORT"
