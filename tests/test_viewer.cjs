const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function viewer() {
  const template = fs.readFileSync(path.join(__dirname, '../.agents/skills/3d-print/assets/viewer.html'), 'utf8');
  const script = [...template.matchAll(/<script>([\s\S]*?)<\/script>/g)][0][1];
  const model = {parts: [
    {name:'Base', vertices: [[-3,-2,0],[-1,-2,0],[-1,0,0]], faces: [[0,1,2]], explode: [-.4,-.2,0]},
    {name:'Wheel', vertices: [[1,1,0],[3,1,0],[1,3,0]], faces: [[0,1,2]], explode: [.8,.4,.5]},
    {name:'Frame', vertices: [[0,0,0],[.2,0,0],[0,.2,0]], faces: [[0,1,2]]},
  ]};
  const noop = () => {};
  const element = () => ({hidden:true, children:[], dataset:{}, value:0,
    style:{setProperty:noop}, classList:{add:noop}, setAttribute:noop,
    removeAttribute:noop, addEventListener:noop,
    append(...children) {this.children.push(...children)},
    replaceChildren(...children) {this.children=children},
    getBoundingClientRect:() => ({width:1200,height:800})});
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
  let scheduled, timer;
  const listeners = new Map();
  const document = {getElementById:get, addEventListener:(event,listener)=>listeners.set(event,listener),
    querySelectorAll:() => buttons,
    createElement:element, querySelector:get,
    createElementNS:() => Object.assign(element(), {children:[element(),element(),element()]}),
  };
  vm.runInNewContext(script, {document, devicePixelRatio:1,
    requestAnimationFrame:callback => {scheduled=callback; return 1},
    setTimeout:callback => {timer=callback; return 1}, clearTimeout:()=>{timer=null},
    ResizeObserver:class {observe() {}}, Float32Array, Map});
  const frame = () => {scheduled(); return [...positions]};
  const explode = value => {get('explode').value=value; get('explode').oninput(); return frame()};
  return {frame, explode, get, buttons, publish:detail=>listeners.get('printlab-motion')({detail}), tick:()=>timer()};
}

test('exploding translates parts without changing scale or recentering', () => {
  const {frame, explode, get, buttons} = viewer();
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
      if(axis<2) assert.ok(Math.abs(assembled[i])<1, 'assembled model stays in frame');
    }
  }
  get('reset').onclick();
  const reset=frame();
  buttons[0].onclick(); frame();
  assert.deepEqual(explode(0), reset);
  assert.equal(get('error').hidden, true);
});

test('motion rotates a part about an offset pivot, jumps to a failure, and clears stale playback', () => {
  const {frame, explode, get, buttons, publish, tick} = viewer();
  const toggle = get('.dock').children.find(child=>child.id==='motion-toggle');
  assert.equal(toggle.hidden, true);
  buttons[1].onclick();
  const assembled = explode(0);
  const exploded = explode(100);
  const poses = [
    {input:0, parts:{}},
    {input:90, parts:{Wheel:[0,-1,0,3,1,0,0,-1,0,0,1,0]}},
    {input:180, parts:{Wheel:[-1,0,0,4,0,-1,0,2,0,0,1,0]}},
  ];
  const nominal = {label:'Nominal',driver:'Wheel',unit:'°',poses,
    checks:[{label:'Clearance',passed:true,detail:'Wheel clears bracket.'}]};
  const loaded = {...nominal,label:'Loaded',
    checks:[{label:'Clearance',passed:false,detail:'Wheel hits bracket.',sample:1}]};
  publish({passed:false,cases:[nominal,loaded]});
  toggle.onclick();
  const rotated=frame();
  assert.equal(get('motion-scrub').value,1);
  assert.equal(get('motion-position').textContent,'90°');
  assert.equal(get('explodeControl').hidden,true);
  assert.deepEqual(rotated.slice(0,9),assembled.slice(0,9));
  assert.deepEqual(rotated.slice(18),assembled.slice(18));
  const mm=368/(Math.hypot(6,5)/2);
  for(const [i,[dx,dy]] of [[1,-1],[-1,1],[-1,-3]].entries()) {
    const index=9+i*3;
    assert.ok(Math.abs(rotated[index]-assembled[index]-2*mm*dx/1200)<1e-6);
    assert.ok(Math.abs(rotated[index+1]-assembled[index+1]-2*mm*dy/800)<1e-6);
  }
  get('motion-play').onclick(); tick(); frame();
  assert.equal(get('motion-scrub').value,2);
  assert.equal(get('motion-play').textContent,'Play');
  const report = get('motion-report');
  assert.equal(report.open,true);
  const [label,,jump] = get('motion-checks').children[0].children;
  assert.equal(label.textContent,'Clearance · Failed');
  jump.onclick();
  assert.deepEqual(frame(),rotated);
  get('motion-case').value=0;
  get('motion-case').onchange();
  assert.equal(report.open,false);
  assert.equal(get('motion-checks').children[0].children[0].textContent,'Clearance');
  assert.deepEqual(frame(),assembled);
  publish(null);
  assert.equal(toggle.hidden,true);
  assert.equal(get('explodeControl').hidden,false);
  assert.deepEqual(frame(),exploded);
});
