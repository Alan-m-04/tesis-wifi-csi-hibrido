const conditions = {E: 'Vacío (E)', S: 'Sentado (S)', abstain: 'sin decisión'};
const decimal = new Intl.NumberFormat('es', {maximumFractionDigits: 3});

function append(parent, tag, text, className) {
  const element = parent.ownerDocument.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  parent.append(element);
  return element;
}

export function attachReplay(doc, connect) {
  const button = doc.getElementById('iniciar');
  const status = doc.getElementById('status');
  const windows = doc.getElementById('ventanas');

  button.addEventListener('click', () => {
    button.disabled = true;
    status.textContent = 'Verificando evidencia de ajuste…';
    windows.replaceChildren();
    let current;
    const stream = connect('/api/reproduccion-ajuste');

    stream.onmessage = ({data}) => {
      const event = JSON.parse(data);
      const key = `${event.connection} · Ventana ${event.number}`;
      if (current?.key !== key) {
        const section = append(windows, 'section', '', 'card pilot-block');
        append(section, 'h3', key);
        current = {key, section, state: append(section, 'p', '', 'state')};
      }
      if (event.state === 'receiving') {
        status.textContent = key;
        current.state.textContent = 'recibiendo';
        current.expected = event.expected;
        current.rows = append(current.section, 'p', `0/${event.expected} filas CSI`);
        append(current.section, 'p', `T0 ${event.t0} ns · T1 ${event.t1} ns (reloj del host original)`, 'fine');
      } else if (event.state === 'row') {
        current.rows.textContent = `${event.received}/${current.expected} filas CSI · recepción ${event.returned_ns} ns`;
      } else if (event.state === 'decision') {
        current.state.textContent = 'Ventana admitida';
        const prediction = event.prediction;
        append(current.section, 'p', `LLTF52 · ${conditions[prediction.lltf52]} · ${decimal.format(prediction.inference_ns / 1000)} µs`);
        append(current.section, 'p', `RSSI · ${conditions[prediction.rssi_reference]} · ${decimal.format(prediction.rssi_dBm)} dBm`);
        append(current.section, 'p', `Condición declarada para comparar · ${conditions[event.declared]}`);
      } else if (event.state === 'no_decision') {
        current.state.textContent = 'sin decisión';
        append(current.section, 'p', 'Evidencia insuficiente para admitir la ventana.');
      }
    };
    stream.addEventListener('done', () => {
      stream.close();
      button.disabled = false;
      status.textContent = 'Reproducción terminada';
    });
    stream.onerror = () => {
      stream.close();
      button.disabled = false;
      status.textContent = 'Reproducción interrumpida';
      if (current?.state.textContent === 'recibiendo') current.state.textContent = 'sin decisión';
    };
  });
}

if (typeof document !== 'undefined') {
  attachReplay(document, (url) => new EventSource(url));
}
