// Two graphs. dag() is what is computed from what, so that a change recomputes only what follows from it.
// relations() is how the parts of a scene belong together, for the relationship view.
// Plain data in, plain data out. No DOM, no imports.

const LIMIT = 100000;

function findCycle(ids, inputsOf) {
  // Depth first with its own stack: a long chain must not overflow the call stack.
  const state = new Map();
  for (const start of ids) {
    if (state.get(start)) continue;
    const stack = [[start, 0]]; state.set(start, 1);
    while (stack.length) {
      const top = stack[stack.length - 1], inputs = inputsOf(top[0]);
      if (top[1] >= inputs.length) { state.set(top[0], 2); stack.pop(); continue; }
      const next = inputs[top[1]++];
      if (state.get(next) === 1) {
        const path = stack.map(s => s[0]);
        // The stack runs from a result to its inputs; the path is told the way data flows.
        return [...path.slice(path.indexOf(next)), next].reverse();
      }
      if (!state.get(next)) { state.set(next, 1); stack.push([next, 0]); }
    }
  }
  return null;
}

// nodes: {id:{value}} for an input, {id:{deps:[ids], run(...values)}} for something computed. An object or a Map.
// Throws for an unknown input and for a cycle; a cycle error has .path, first and last id the same.
export function dag(nodes) {
  const table = new Map(nodes instanceof Map ? nodes : Object.entries(nodes));
  if (table.size > LIMIT) throw new Error('The dependency graph has more than ' + LIMIT + ' nodes.');
  const deps = new Map(), after = new Map(), values = new Map(), counts = new Map(), stale = new Set();
  for (const id of table.keys()) after.set(id, []);
  for (const [id, node] of table) {
    const list = [...(node.deps || [])];
    if (list.length && typeof node.run !== 'function') throw new Error('"' + id + '" has inputs but nothing to compute.');
    for (const from of list) {
      if (!table.has(from)) throw new Error('"' + id + '" depends on "' + from + '", which does not exist.');
      after.get(from).push(id);
    }
    deps.set(id, list); counts.set(id, 0);
    if (node.run) stale.add(id); else values.set(id, node.value);
  }
  const loop = findCycle(table.keys(), id => deps.get(id));
  if (loop) { const e = new Error('These depend on each other in a circle: ' + loop.join(' → ') + '.'); e.name = 'CycleError'; e.path = loop; throw e; }
  // Kahn's order, in the order the nodes were given, so it is the same every time.
  const waiting = new Map([...deps].map(([id, d]) => [id, d.length])), sorted = [...table.keys()].filter(id => !waiting.get(id));
  for (let i = 0; i < sorted.length; i++) for (const to of after.get(sorted[i])) { const n = waiting.get(to) - 1; waiting.set(to, n); if (!n) sorted.push(to); }
  const known = id => { if (!table.has(id)) throw new Error('There is no node "' + id + '" in the dependency graph.'); };
  return {
    order: () => [...sorted],
    deps: id => { known(id); return [...deps.get(id)]; },
    get: id => { known(id); return values.get(id); },
    count: id => { known(id); return counts.get(id); },
    // Gives an input a new value. The same value again changes nothing.
    set(id, value) {
      known(id);
      if (table.get(id).run) throw new Error('"' + id + '" is computed; it cannot be set.');
      if (Object.is(values.get(id), value)) return false;
      values.set(id, value); for (const to of after.get(id)) stale.add(to);
      return true;
    },
    // Recomputes what is out of date, and what follows from the ids in changed. Every node runs at most once, after all its inputs.
    // A node whose result is the very same as before does not make the ones after it run.
    evaluate(changed = []) {
      for (const id of changed) { known(id); if (table.get(id).run) stale.add(id); else for (const to of after.get(id)) stale.add(to); }
      const ran = [];
      if (stale.size) for (const id of sorted) {
        if (!stale.has(id)) continue;
        const value = table.get(id).run(...deps.get(id).map(d => values.get(d)));   // if this throws, the node stays out of date
        stale.delete(id); counts.set(id, counts.get(id) + 1); ran.push(id);
        if (!values.has(id) || !Object.is(values.get(id), value)) { values.set(id, value); for (const to of after.get(id)) stale.add(to); }
      }
      return { ran, values: new Map(values) };
    },
  };
}

// Groups of nodes that hang together, whatever way the arrows point.
export function components(ids, edges) {
  const up = new Map([...ids].map(id => [id, id]));
  const root = id => { while (up.get(id) !== id) { up.set(id, up.get(up.get(id))); id = up.get(id); } return id; };
  for (const e of edges) if (up.has(e.from) && up.has(e.to)) up.set(root(e.to), root(e.from));
  const out = new Map();
  for (const id of up.keys()) { const r = root(id); if (!out.has(r)) out.set(r, []); out.get(r).push(id); }
  return [...out.values()];
}

// Arrows: group → what is in it, object → its material, material → its texture, cut → its two shapes,
// light → what it is fixed to, object → the artifact it shows. A selected node's `object` says what to highlight in the scene.
export function relations(scene) {
  const nodes = [], edges = [], seen = new Set(), pairs = new Set();
  const node = (id, kind, name, object = null) => { if (!seen.has(id)) { seen.add(id); nodes.push({ id, kind, name, object }); } };
  const edge = (from, to, kind) => { const key = JSON.stringify([from, to, kind]); if (seen.has(from) && seen.has(to) && !pairs.has(key)) { pairs.add(key); edges.push({ from, to, kind }); } };
  const objects = Object.entries(scene.objects || {}), materials = Object.entries(scene.materials || {}), lights = Object.entries(scene.lights || {}), links = scene.links || [];
  for (const [id, o] of objects) node(id, 'object', o.name || id, id);
  for (const [id, m] of materials) node(id, 'material', m.name || id);
  for (const [id, l] of lights) node(id, 'light', l.name || id);
  for (const id of Object.keys(scene.assets || {})) node('asset:' + id, 'asset', id);
  for (const l of links) node('artifact:' + l.artifact, 'artifact', String(l.artifact), l.object);
  for (const [id, o] of objects) {
    const s = o.source || {};
    if (o.parent) edge(o.parent, id, 'contains');
    if (o.mat) edge(id, o.mat, 'material');
    for (const m of s.mats || []) if (m) edge(id, m, 'material');
    if (o.kind === 'csg') for (const x of [s.a, s.b]) if (x) edge(id, x, 'shape');
    if (s.asset) edge(id, 'asset:' + s.asset, 'data');
  }
  for (const [id, m] of materials) if (m.map) edge(id, 'asset:' + m.map, 'texture');
  for (const [id, l] of lights) if (l.parent) edge(id, l.parent, 'fixed to');
  for (const l of links) edge(l.object, 'artifact:' + l.artifact, 'shows');
  return { nodes, edges, components: components(nodes.map(n => n.id), edges) };
}

// Counts arrows, so two arrows between the same two nodes are two.
export function degree(graph, id) {
  if (!graph.nodes.some(n => n.id === id)) return null;
  let inward = 0, outward = 0;
  for (const e of graph.edges) { if (e.to === id) inward++; if (e.from === id) outward++; }
  return { in: inward, out: outward };
}
