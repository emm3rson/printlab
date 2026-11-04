const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

test('exploding translates parts without changing scale or recentering', () => {
  const template = fs.readFileSync(path.join(__dirname, '../.agents/skills/3d-print/assets/viewer.html'), 'utf8');
  const script = [...template.matchAll(/<script>([\s\S]*?)<\/script>/g)][0][1];
  const model = {parts: [
    {vertices: [[-3,-2,0],[-1,-2,0],[-1,0,0]], faces: [[0,1,2]], explode: [-.4,-.2,0]},
    {vertices: [[1,1,0],[3,1,0],[1,3,0]], faces: [[0,1,2]], explode: [.8,.4,.5]},
    {vertices: [[0,0,0],[.2,0,0],[0,.2,0]], faces: [[0,1,2]]},
  ]};
  const noop = () => {};
  const element = () => ({hidden:true, children:[], dataset:{}, value:0,
    style:{setProperty:noop}, classList:{add:noop}, setAttribute:noop,
    removeAttribute:noop, addEventListener:noop, append:noop,
    getBoundingClientRect:() => ({width:1000,height:800})});
  const elements = new Map();
  const get = id => {if(!elements.has(id)) elements.set(id, element()); return elements.get(id)};
  get('model-data').textContent = JSON.stringify(model);
  let buffer, bound, positions;
  const gl = new Proxy({
    TRIANGLES:4, LINES:1,
    createBuffer:() => ({}), bindBuffer:(_, b) => {bound=b},
    bufferData:(_, data) => {bound.data=[...data]},
    vertexAttribPointer:location => {if(location==='position') buffer=bound},
    getAttribLocation:(_, name) => name,
    drawArrays:mode => {if(mode===4) positions=buffer.data},
    getShaderParameter:() => true, getProgramParameter:() => true,
  }, {get:(target,key) => target[key] ?? noop});
  get('model').getContext = () => gl;
  const buttons = ['iso','top','side','bottom'].map(view => Object.assign(element(), {dataset:{view}}));
  let scheduled;
  const document = {getElementById:get, addEventListener:noop,
    querySelectorAll:() => buttons,
    createElement:element, querySelector:element,
    createElementNS:() => Object.assign(element(), {children:[element(),element(),element()]}),
  };
  vm.runInNewContext(script, {document, devicePixelRatio:1,
    requestAnimationFrame:callback => {scheduled=callback; return 1},
    ResizeObserver:class {observe() {}}, Float32Array, Map});
  const frame = () => {scheduled(); return [...positions]};
  const explode = value => {get('explode').value=value; get('explode').oninput(); return frame()};
  frame();
  for(const button of buttons) {
    button.onclick(); frame();
    const assembled=explode(0), halfway=explode(50), separated=explode(100);
    assert.deepEqual(separated.slice(18), assembled.slice(18), 'a stationary part stays fixed on screen');
    for(let part=0; part<2; part++) for(let vertex=0; vertex<3; vertex++) for(let axis=0; axis<3; axis++) {
      const i=part*9+vertex*3+axis, anchor=part*9+axis;
      // Every vertex in a rigid part must receive exactly the same translation.
      assert.ok(Math.abs((separated[i]-assembled[i])-(separated[anchor]-assembled[anchor])) < 1e-6);
      assert.ok(Math.abs(halfway[i]-(assembled[i]+separated[i])/2) < 1e-6);
      if(axis<2) assert.ok(Math.abs(separated[i])<1, 'full separation stays in frame');
    }
  }
  get('reset').onclick();
  const reset=frame();
  buttons[0].onclick(); frame();
  assert.deepEqual(explode(0), reset);
  assert.equal(get('error').hidden, true);
});
