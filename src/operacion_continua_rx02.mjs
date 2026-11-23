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
  source_finished: 'Ensayo técnico finalizado.',
  source_suspended: 'Ensayo técnico suspendido por pérdida o calidad de señal.',
  acquisition_error: 'La adquisición se interrumpió por un error.',
  availability_lost: 'Se perdió la recepción CSI.',
  availability_gap: 'Se detectó un hueco en la recepción CSI.',
  initial_availability_timeout: 'No se confirmó el arranque y la recepción inicial.',
  receive_coverage: 'La cobertura de recepción es insuficiente.',
  io_error: 'El lector UART informó un error.',
  reader_ended: 'El lector UART dejó de recibir datos.',
  storage_error: 'Falló el almacenamiento de la adquisición.',
  membership_mismatch: 'Las filas difieren de la ventana sellada.',
  journal_unavailable: 'El registro dejó de estar disponible.',
  disconnected: 'El tablero perdió la conexión con el servicio.',
  expired: 'Esperando una nueva ventana.'};

export function attachContinuous(doc, connect, timers = globalThis) {
  const element = (id) => doc.getElementById(id);
  const stream = connect(doc.body?.dataset.endpoint ?? '/api/continuo-ajuste');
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
    const count = event.minimum ? `${event.received} filas CSI (mínimo ${event.minimum})` :
      `${event.received}${event.expected === undefined ? '' : `/${event.expected}`} filas CSI`;
    show('cobertura', Number.isInteger(event.received) ? count : '');
    show('prediccion', '');
    const code = event.quality?.reason ?? event.reason;
    show('motivo', code ? reasons[code] ?? reasons[code.split(':')[0]] ?? code : '');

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
