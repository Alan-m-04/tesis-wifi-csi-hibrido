const labels = {starting: 'iniciando', receiving: 'recibiendo', valid: 'ventana válida',
  no_decision: 'sin decisión', stopped: 'detenido'};
const conditions = {E: 'Vacío (E)', S: 'Sentado (S)', abstain: 'sin decisión'};
const reasons = {evidence_missing: 'Faltan datos de origen.',
  evidence_invalid: 'La evidencia de origen es inválida.',
  model_or_evidence_invalid: 'El modelo o la evidencia de origen no pasó la comprobación.',
  invalid_rows: 'Se detectaron filas inválidas.',
  window_not_admitted: 'La ventana no cumple los criterios originales.',
  result_not_admitted: 'El resultado carece de una ventana completa y admitida.',
  features_not_evaluable: 'Los rasgos de la ventana no son evaluables.',
  model_integrity: 'Falló la comprobación del modelo congelado.',
  stream_incomplete: 'El flujo terminó con datos insuficientes.',
  interrupted: 'La ventana se interrumpió antes de completarse.',
  stop_requested: 'Parada solicitada.',
  journal_unavailable: 'El registro dejó de estar disponible.',
  disconnected: 'El tablero perdió la conexión con el servicio.',
  expired: 'Esperando una nueva ventana.'};

export function attachContinuous(doc, connect, timers = globalThis) {
  const element = (id) => doc.getElementById(id);
  const stream = connect('/api/continuo-ajuste');
  let expiry;

  function show(id, value) {
    const node = element(id);
    node.textContent = value;
    node.hidden = !value;
  }

  function render(event) {
    timers.clearTimeout(expiry);
    element('status').textContent = labels[event.state] ?? labels.no_decision;
    show('ventana', event.connection ? `Ciclo ${event.cycle} · ${event.connection} · Ventana ${event.number}` : '');
    show('cobertura', Number.isInteger(event.received) ?
      `${event.received}${event.expected === undefined ? '' : `/${event.expected}`} filas CSI` : '');
    show('prediccion', '');
    const code = event.quality?.reason ?? event.reason;
    show('motivo', code ? reasons[code] ?? 'Fallo del servicio.' : '');

    if (event.state === 'valid' && event.prediction) {
      const pred = event.prediction;
      show('prediccion', `Ventana cerrada · LLTF52 ${conditions[pred.lltf52]} · RSSI ${conditions[pred.rssi_reference]}`);
      expiry = timers.setTimeout(() => render({state: 'no_decision', reason: 'expired'}), event.valid_for_ms);
    }
  }

  stream.onmessage = ({data}) => {
    const event = JSON.parse(data);
    render(event);
    if (event.state === 'stopped') stream.close();
  };
  stream.onerror = () => render({state: 'stopped', reason: 'disconnected'});
}

if (typeof document !== 'undefined') {
  attachContinuous(document, (url) => new EventSource(url));
}
