import assert from 'node:assert/strict';
import {attachContinuous} from '../../src/operacion_continua_rx02.mjs';

const elements = Object.fromEntries(['status', 'ventana', 'cobertura', 'prediccion', 'motivo']
  .map((name) => [name, {textContent: '', hidden: true}]));
const stream = {close() { this.closed = true; }};
const scheduled = new Map();
let timer = 0;
const timers = {
  setTimeout(fn, ms) { assert.equal(ms, 1000); scheduled.set(++timer, fn); return timer; },
  clearTimeout(id) { scheduled.delete(id); },
};
attachContinuous({getElementById: (id) => elements[id]}, (route) => {
  assert.equal(route, '/api/continuo-ajuste');
  return stream;
}, timers);

function send(state, extra = {}) {
  stream.onmessage({data: JSON.stringify({state, ...extra})});
}
function unpredicted(state) {
  assert.equal(elements.status.textContent, state);
  assert(elements.prediccion.hidden);
  assert.equal(elements.prediccion.textContent, '');
}
const decision = {prediction: {lltf52: 'E', rssi_reference: 'S'}, valid_for_ms: 1000};

send('starting');
unpredicted('iniciando');
send('receiving', {received: 4, expected: 150});
unpredicted('recibiendo');
assert.equal(elements.cobertura.textContent, '4/150 filas CSI');

send('valid', decision);
assert.equal(elements.status.textContent, 'ventana válida');
assert.match(elements.prediccion.textContent, /LLTF52 Vacío.*RSSI Sentado/);
send('receiving', {received: 0, expected: 150});
unpredicted('recibiendo');
assert.equal(scheduled.size, 0);

send('valid', decision);
send('no_decision', {quality: {reason: 'invalid_rows'}});
unpredicted('sin decisión');
assert.match(elements.motivo.textContent, /filas inválidas/);
send('no_decision', {quality: {reason: 'evidence_missing'}});
unpredicted('sin decisión');
assert.match(elements.motivo.textContent, /Faltan datos/);

send('valid', decision);
const [expire] = scheduled.values();
expire();
unpredicted('sin decisión');
send('valid', decision);
stream.onerror();
unpredicted('detenido');
assert.match(elements.motivo.textContent, /perdió la conexión/);

send('valid', decision);
send('stopped', {reason: 'stop_requested'});
unpredicted('detenido');
assert(stream.closed);
