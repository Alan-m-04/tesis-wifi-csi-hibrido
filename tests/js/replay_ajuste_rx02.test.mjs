import assert from 'node:assert/strict';
import {attachReplay} from '../../src/replay_ajuste_rx02.mjs';

class Element {
  children = [];
  listeners = {};
  textContent = '';
  constructor(doc) { this.ownerDocument = doc; }
  append(node) { this.children.push(node); }
  replaceChildren() { this.children = []; }
  addEventListener(name, handler) { this.listeners[name] = handler; }
  text() { return [this.textContent, ...this.children.map((node) => node.text())].join(' '); }
}

const doc = {createElement: () => new Element(doc), getElementById: (name) => nodes[name]};
const nodes = Object.fromEntries(['iniciar', 'status', 'ventanas'].map((name) => [name, new Element(doc)]));
const stream = {listeners: {}, addEventListener(name, cb) { this.listeners[name] = cb; },
  close() { this.closed = true; }};
attachReplay(doc, (route) => {
  assert.equal(route, '/api/reproduccion-ajuste');
  return stream;
});

const show = (number, state, fields = {}) => stream.onmessage({
  data: JSON.stringify({connection: 'RX02-PIL-F01', number, state, ...fields}),
});

nodes.iniciar.listeners.click();
assert(nodes.iniciar.disabled);
show(1, 'receiving', {expected: 150, t0: '500', t1: '30000000500'});
show(1, 'row', {received: 149, returned_ns: '29800000500'});
assert.match(nodes.ventanas.text(), /recibiendo.*149\/150.*T0 500 ns.*T1 30000000500 ns/);
assert.doesNotMatch(nodes.ventanas.text(), /LLTF52|RSSI|Condición declarada/);
show(1, 'decision', {declared: 'E', prediction: {lltf52: 'S', rssi_reference: 'abstain',
  inference_ns: 5500, rssi_dBm: -51}});
assert.match(nodes.ventanas.text(), /Ventana admitida.*LLTF52.*Sentado.*RSSI.*sin decisión.*Condición declarada.*Vacío/);
show(2, 'no_decision', {received: 0});
const rejected = nodes.ventanas.children[1].text();
assert.match(rejected, /sin decisión/);
assert.doesNotMatch(rejected, /LLTF52|RSSI|Condición declarada/);
stream.listeners.done();
assert(stream.closed && !nodes.iniciar.disabled);
assert.match(nodes.status.textContent, /terminada/);

nodes.iniciar.listeners.click();
show(1, 'receiving', {expected: 150, t0: '500', t1: '30000000500'});
stream.onerror();
assert.equal(nodes.ventanas.children.length, 1);
assert.match(nodes.ventanas.text(), /sin decisión/);
assert.match(nodes.status.textContent, /interrumpida/);
