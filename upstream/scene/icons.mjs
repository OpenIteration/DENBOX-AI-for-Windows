// The 3D workspace icon set: original line drawings on a 24 px grid.
// Rules of the set: art inside 3..21, one 1.75 stroke, round caps and joins, no fills, 45 degree arrow heads,
// a dot for a point you can grab, a broken line for something hidden, removed or only a guide.
// icon(name) gives path strings for <path d>; the UI makes the elements itself and names the button in words.

const n = v => String(Math.round(v * 100) / 100);
const at = (x, y, r, deg) => [x + r * Math.cos(deg * Math.PI / 180), y + r * Math.sin(deg * Math.PI / 180)];
const dot = (x, y) => `M${n(x)} ${n(y)}h.01`;
const bead = (x, y) => `M${n(x - .5)} ${n(y)}a.5 .5 0 1 0 1 0a.5 .5 0 1 0 -1 0z`;
const ring = (x, y, r) => `M${n(x - r)} ${n(y)}a${n(r)} ${n(r)} 0 1 0 ${n(2 * r)} 0a${n(r)} ${n(r)} 0 1 0 ${n(-2 * r)} 0z`;
const oval = (x, y, a, b) => `M${n(x - a)} ${n(y)}a${n(a)} ${n(b)} 0 1 0 ${n(2 * a)} 0a${n(a)} ${n(b)} 0 1 0 ${n(-2 * a)} 0z`;
// Degrees run clockwise from the right, as the screen does.
const arc = (x, y, r, from, to) => {
  const [a, b] = at(x, y, r, from), [c, d] = at(x, y, r, to), s = to - from;
  return `M${n(a)} ${n(b)}A${n(r)} ${n(r)} 0 ${Math.abs(s) > 180 ? 1 : 0} ${s > 0 ? 1 : 0} ${n(c)} ${n(d)}`;
};
const tip = (x, y, deg, size = 3.6) => {
  const [a, b] = at(x, y, size, deg + 135), [c, d] = at(x, y, size, deg - 135);
  return `M${n(a)} ${n(b)}L${n(x)} ${n(y)}L${n(c)} ${n(d)}`;
};
const box = (x, y, w, h, r = 1.5) => `M${n(x + r)} ${n(y)}h${n(w - 2 * r)}a${r} ${r} 0 0 1 ${r} ${r}v${n(h - 2 * r)}a${r} ${r} 0 0 1 ${-r} ${r}h${n(2 * r - w)}a${r} ${r} 0 0 1 ${-r} ${-r}v${n(2 * r - h)}a${r} ${r} 0 0 1 ${r} ${-r}z`;
const gem = (x, y, r) => `M${n(x)} ${n(y - r)}L${n(x + r)} ${n(y)}L${n(x)} ${n(y + r)}L${n(x - r)} ${n(y)}z`;
const corners = 'M3.5 8V5.5a2 2 0 0 1 2-2H8M16 3.5h2.5a2 2 0 0 1 2 2V8M20.5 16v2.5a2 2 0 0 1-2 2H16M8 20.5H5.5a2 2 0 0 1-2-2V16';
const cube = ['M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z', 'M4.2 7.5L12 12l7.8-4.5M12 12v9'];
const page = 'M13.5 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8.5zM13.5 3v4a1.5 1.5 0 0 0 1.5 1.5h4';
const tray = 'M4 15v3.5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V15';
const eye = 'M2.8 12C5 8 8.2 6 12 6s7 2 9.2 6c-2.2 4-5.4 6-9.2 6s-7-2-9.2-6z';
const bubble = 'M6 4h12a2.5 2.5 0 0 1 2.5 2.5v7A2.5 2.5 0 0 1 18 16h-6l-4.5 4v-4H6a2.5 2.5 0 0 1-2.5-2.5v-7A2.5 2.5 0 0 1 6 4z';
const rays = (x, y, a, b, list) => list.map(d => { const p = at(x, y, a, d), q = at(x, y, b, d); return `M${n(p[0])} ${n(p[1])}L${n(q[0])} ${n(q[1])}`; }).join('');
const eight = [0, 45, 90, 135, 180, 225, 270, 315];

const sets = {
  view: {
    select: ['M5 4l5.2 15 2.7-6.1L19 10.2z', 'M13.5 13.5L19 19'],
    orbit: [ring(12, 12, 5), 'M5.4 10C3.7 10.7 2.8 11.5 2.8 12.3c0 1.8 4.1 3.2 9.2 3.2s9.2-1.4 9.2-3.2c0-.8-.9-1.6-2.6-2.3', bead(18.6, 9.7)],
    pan: ['M8 13V6.5a1.5 1.5 0 0 1 3 0V11', 'M11 11V4.75a1.5 1.5 0 0 1 3 0V11', 'M14 11V6.25a1.5 1.5 0 0 1 3 0V12', 'M17 10a1.5 1.5 0 0 1 3 0v4.5a6.5 6.5 0 0 1-6.5 6.5h-.8a6.5 6.5 0 0 1-5.3-2.7L4 13.9a1.5 1.5 0 0 1 2.4-1.8L8 14.2'],
    zoom: [ring(10.5, 10.5, 6.5), 'M15.3 15.3L20.5 20.5', 'M10.5 8v5M8 10.5h5'],
    'zoom-out': [ring(10.5, 10.5, 6.5), 'M15.3 15.3L20.5 20.5', 'M8 10.5h5'],
    roll: ['M5.2 14.2l11.4-3.7 2.2 6.6-11.4 3.7z', arc(12, 12.5, 8.8, 200, 318), tip(...at(12, 12.5, 8.8, 321), 55, 3.6)],
    frame: [corners, box(8.5, 8.5, 7, 7)],
    'frame-all': [corners, ring(9.2, 9.8, 1.9), box(12.2, 12, 4.3, 4.3, 1)],
    reset: ['M4 11.2L12 4l8 7.2', 'M6 9.8V18a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V9.8', ring(12, 14, 2)],
    viewport: [box(3, 4.5, 18, 15, 2), 'M3 14.5l5-3.5 4.5 3.5 3-2 5.5 3.5', dot(16, 8.5)],
    perspective: ['M8.5 5h7L20.5 19h-17z', 'M6 12h12M12 5v14'],
    orthographic: [box(4, 4, 16, 16, 2), 'M4 12h16M12 4v16'],
    grid: ['M9 3.5v17M15 3.5v17M3.5 9h17M3.5 15h17'],
    axes: ['M10 14V3.8M10 14h10.2M10 14l-5.5 5.5', tip(10, 3.5, -90, 3.2), tip(20.5, 14, 0, 3.2), bead(4.5, 19.5)],
    split: [box(3, 4.5, 18, 15, 2), 'M12 4.5v15'],
    fullscreen: ['M14 10l6-6M10 14l-6 6', 'M15 4h5v5M9 20H4v-5'],
    show: [eye, ring(12, 12, 2.7)],
    hide: ['M8.6 6.7A10 10 0 0 1 12 6c3.8 0 7 2 9.2 6a15 15 0 0 1-2.3 3.1M15.6 17.3A10 10 0 0 1 12 18c-3.8 0-7-2-9.2-6a15 15 0 0 1 2.5-3.3', 'M4.5 4.5l15 15'],
  },
  edit: {
    move: ['M12 3.5v17M3.5 12h17', tip(12, 3.2, -90, 3.4), tip(20.8, 12, 0, 3.4), tip(12, 20.8, 90, 3.4), tip(3.2, 12, 180, 3.4)],
    rotate: [arc(12, 12.5, 8, -10, 285), tip(...at(12, 12.5, 8, 288), 18), dot(12, 12.5)],
    scale: [box(3.5, 12.5, 8, 8), 'M3.5 9V5.5a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H15', 'M12.5 11.5L16.5 7.5', tip(16.8, 7.2, -45, 3.2)],
    snap: ['M5 4h4v8a3 3 0 0 0 6 0V4h4v8a7 7 0 0 1-14 0z', 'M5 8h4M15 8h4', 'M12 21.2v-.2'],
    pivot: [ring(12, 12, 4.5), 'M12 3v5M12 16v5M3 12h5M16 12h5', dot(12, 12)],
    hinge: ['M5.5 18.5H20', 'M5.5 18.5L15.2 5', arc(5.5, 18.5, 9, -50, -4), ring(5.5, 18.5, 2)],
    mirror: ['M12 3v2.5M12 8.5v2M12 13.5v2M12 18.5V21', 'M8.5 6.5L3.5 17.5h5zM15.5 6.5l5 11h-5z'],
    align: ['M4 3.5v17', box(7.5, 5.5, 12.5, 4.5, 1.2), box(7.5, 14, 7.5, 4.5, 1.2)],
    measure: ['M3.5 15.5l12-12 5 5-12 12z', 'M7 12l2 2M10 9l2.5 2.5M13 6l2 2'],
    undo: ['M4 9h10.5a5.5 5.5 0 0 1 0 11H9', tip(3.7, 9, 180, 5.2)],
    redo: ['M20 9H9.5a5.5 5.5 0 0 0 0 11H15', tip(20.3, 9, 0, 5.2)],
    duplicate: [box(8.5, 8.5, 12, 12, 2), 'M5.5 15.5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2'],
    remove: ['M4 6.5h16M9 6.5V5a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 15 5v1.5', 'M6 6.5l.9 12.2a2 2 0 0 0 2 1.8h6.2a2 2 0 0 0 2-1.8L18 6.5', 'M10.2 10.8v5.5M13.8 10.8v5.5'],
    rename: ['M4 20l1-4.5L16 4.5a2.1 2.1 0 0 1 3 0l.5.5a2.1 2.1 0 0 1 0 3L8.5 19z', 'M13.8 6.7l3.5 3.5'],
    lock: [box(5, 10.5, 14, 10, 2), 'M8 10.5V7.5a4 4 0 0 1 8 0v3', 'M12 14.5v2'],
    unlock: [box(5, 10.5, 14, 10, 2), 'M8 10.5V7.5a4 4 0 0 1 7.7-1.5', 'M12 14.5v2'],
  },
  shape: {
    object: cube,
    mesh: ['M12 3l8.5 15H3.5z', 'M7.75 10.5h8.5L12 18z'],
    group: [corners, 'M12 7.2l4.2 2.4v4.8L12 16.8l-4.2-2.4V9.6z'],
    box: cube,
    sphere: [ring(12, 12, 8.5), 'M3.5 12c0 1.9 3.8 3.4 8.5 3.4s8.5-1.5 8.5-3.4'],
    cylinder: [oval(12, 6, 7, 2.6), 'M5 6v12c0 1.4 3.1 2.6 7 2.6s7-1.2 7-2.6V6'],
    plane: ['M8 7h13l-5 10H3z'],
    tube: ['M4 17v-5a7.5 7.5 0 0 1 7.5-7.5H17M10.5 17v-4a2 2 0 0 1 2-2H17', oval(7.25, 17.3, 3.25, 1.8), oval(17.3, 7.75, 1.8, 3.25)],
    curve: ['M4 20C4 12.5 7 8 12 8s8 4.5 8 12', 'M5.9 6.5H10M14 6.5h4.1', box(10, 4.5, 4, 4, .8), ring(4.3, 6.5, 1.6), ring(19.7, 6.5, 1.6)],
    patch: ['M4 7.5C9 3.5 14 9.5 20 5.5v11c-6 4-11-2-16 2z', 'M4 13c5-4 10 2 16-2M12 6.8v11'],
    vertex: ['M12 8.6L5 19M12 8.6L19 19', ring(12, 6, 2.6), 'M8.8 19h6.4'],
    edge: ['M6.4 17.6L17.6 6.4', ring(5, 19, 2), ring(19, 5, 2)],
    face: ['M9 5l5.7 14H3.3z', 'M12.5 5h2.5M18.3 5h2.4l-.9 2.2M18.7 9.8l-1 2.5M16.7 14.9l-1 2.4', bead(9, 14.5)],
    solid: ['M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z', 'M4.2 7.5L12 12l7.8-4.5M12 12v9', 'M15 13.7v3.9M17.5 12.2v3.9'],
    wire: ['M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z', 'M12 3v18M4.2 7.5l15.6 9M19.8 7.5l-15.6 9'],
    normals: ['M3.5 17.5L12 14l8.5 3.5L12 21z', 'M12 17.2V4', tip(12, 3.5, -90, 3.8)],
    backface: ['M4.5 5.5h9v13h-9z', 'M17 5.5h2.5V8M19.5 11v2M19.5 16v2.5H17', 'M7.5 12h3'],
    union: ['M5.5 3.5H13a2 2 0 0 1 2 2V9h3.5a2 2 0 0 1 2 2v7.5a2 2 0 0 1-2 2H11a2 2 0 0 1-2-2V15H5.5a2 2 0 0 1-2-2V5.5a2 2 0 0 1 2-2z'],
    subtract: ['M5.5 3.5H13a2 2 0 0 1 2 2V9h-4a2 2 0 0 0-2 2v4H5.5a2 2 0 0 1-2-2V5.5a2 2 0 0 1 2-2z', 'M18.5 9a2 2 0 0 1 2 2M20.5 14v2M20.5 18.5a2 2 0 0 1-2 2M15.8 20.5h-2M11 20.5a2 2 0 0 1-2-2'],
    intersect: ['M10.5 9H15v4.5a1.5 1.5 0 0 1-1.5 1.5H9v-4.5A1.5 1.5 0 0 1 10.5 9z', 'M3.5 6V5.5a2 2 0 0 1 2-2H6M9 3.5h2M14 3.7a2 2 0 0 1 1 1.3M3.5 9v2M3.7 14a2 2 0 0 0 1.3 1', 'M20.5 18v.5a2 2 0 0 1-2 2H18M15 20.5h-2M10 20.3a2 2 0 0 1-1-1.3M20.5 15v-2M20.3 10a2 2 0 0 0-1.3-1'],
    slice: ['M7.5 8V5.5a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2V8', 'M5.5 16v2.5a2 2 0 0 0 2 2h7a2 2 0 0 0 2-2V16', 'M3 12h2.5M8.5 12h2M13.5 12h2M18.5 12H21'],
    topology: ['M7 5.5h10M5.5 7v10M18.5 7v3.5M7 18.5h3.5M6.6 6.6l5 5', ring(5.5, 5.5, 1.7), ring(18.5, 5.5, 1.7), ring(5.5, 18.5, 1.7), 'M14 17l2.3 2.3 4.5-4.8'],
    repair: ['M20 7.2a5 5 0 0 1-6.6 6.1L7.2 19.5a1.9 1.9 0 0 1-2.7-2.7l6.2-6.2A5 5 0 0 1 16.8 4l-2.9 2.9.4 2.8 2.8.4z'],
    tessellate: ['M4 4h16v16H4z', 'M4 20L20 4M12 12v8M12 12h8M12 20l8-8'],
    points: [dot(12, 4), dot(7, 6.5), dot(17, 7), dot(4, 11.5), dot(10, 10.5), dot(14.5, 11.5), dot(20, 12), dot(7, 15.5), dot(12, 15.5), dot(17, 16.5), dot(9.5, 20), dot(14.5, 20.2)],
    lod: [ring(5.5, 18, 2), ring(11, 12.8, 2.6), ring(17, 6.8, 3.6), 'M15 20h5.5M17.5 16h3'],
  },
  look: {
    material: [ring(12, 12, 8.5), arc(12, 12, 5, 185, 262), dot(15.6, 8.1)],
    roughness: [arc(12, 12, 8.5, 90, 270), 'M12 3.5v17', dot(15.5, 6), dot(15.5, 10), dot(15.5, 14), dot(15.5, 18), dot(19, 9), dot(19, 15), dot(19.8, 12)],
    metal: ['M3.5 18.5l2-7h8l2 7z', 'M5.5 11.5L9 6h8l-3.5 5.5M17 6l3.5 6.8-5 5.7'],
    glass: ['M12 4l9 15.5H3z', 'M2.5 11l6 1M15.6 12l6-2M16.4 14l5.2.6'],
    color: ['M12 3.5C8.3 8 6 11 6 14.3a6 6 0 0 0 12 0C18 11 15.7 8 12 3.5z', arc(12, 14.3, 2.9, 90, 175)],
    opacity: [ring(9, 12, 5.5), arc(15, 12, 5.5, -125, 125), 'M11.6 11l2.6 2.6'],
    texture: [box(3.5, 3.5, 17, 17, 2), 'M3.5 9c3.5-2.5 5.5 2 9 .5s4.5-2 8-1.5M3.5 14.5c3.5-2.5 5.5 2 9 .5s4.5-2 8-1.5'],
    uv: [box(3.5, 3.5, 17, 17, 2), 'M7 8v3a2 2 0 0 0 4 0V8M13.5 13l2 4.5 2-4.5'],
    shader: ['M8 5l-5 7 5 7M16 5l5 7-5 7', 'M13.5 7.5l-3 9'],
    light: ['M9 16.2a6.2 6.2 0 1 1 6 0V18H9z', 'M10 21h4', 'M12 14v-3.5'],
    sun: [ring(12, 12, 4), rays(12, 12, 7, 9, eight)],
    spot: ['M9.5 3.5h5l1.5 5H8z', 'M6.8 11.5L4 18M17.2 11.5L20 18M12 11.5v3', oval(12, 19, 5, 1.7)],
    area: [box(4, 4, 16, 5, 1.5), 'M6 12.5l-1.5 6M10 12.5l-.5 7M14 12.5l.5 7M18 12.5l1.5 6'],
    shadow: [ring(10, 8.5, 5), oval(13.8, 18.8, 6.7, 2)],
    environment: [ring(12, 12, 8.5), 'M3.5 12h17', 'M12 3.5c-5 5-5 12 0 17M12 3.5c5 5 5 12 0 17'],
    skybox: ['M8.5 3.5h7v17h-7zM3.5 8.5h17v7h-17z'],
    camera: ['M5 7h2.7l1.5-2.5h5.6L16.3 7H19a2 2 0 0 1 2 2v8.5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z', ring(12, 13, 3.5)],
    lens: ['M4.5 5.5v13', 'M19.5 4.5L7 12l12.5 7.5', arc(7, 12, 9, -30, 30)],
    focus: [ring(12, 12, 6.5), 'M12 2.8v5M12 16.2v5M2.8 12h5M16.2 12h5'],
    exposure: [ring(12, 12, 8.5), 'M6 18L18 6', 'M7.8 9.3h3.4M9.5 7.6v3.4M13 15h3.4'],
    bloom: [ring(12, 12, 2.6), ring(12, 12, 5.8), rays(12, 12, 9, 9.3, eight)],
    pixel: ['M8.5 3.5v17M15.5 3.5v17M3.5 8.5h17M3.5 15.5h17', bead(12, 12)],
    eyedropper: ['M12.5 7.5l4 4M11 9l2.8-2.8M14 6l2-2a2.83 2.83 0 0 1 4 4l-2 2', 'M11.5 8.5l4 4-7 7-4.5.5.5-4.5z'],
    depth: [box(3.5, 3.5, 11, 11, 2), 'M17.5 7v8.5a2 2 0 0 1-2 2H7', 'M20.5 10.5v8a2 2 0 0 1-2 2H10.5'],
    antialias: ['M3.5 20.5h4v-4h4v-4h4v-4h4', 'M3.5 14.5L14.5 3.5'],
    mipmap: [box(3, 4.5, 10, 15, 1.5), 'M16 4.5h5v7h-5z', 'M16 15h2.5v4.5H16z'],
    layers: ['M12 3.5l8.5 4.5-8.5 4.5L3.5 8z', 'M3.5 12l8.5 4.5 8.5-4.5M3.5 16l8.5 4.5 8.5-4.5'],
    ray: ['M3.5 4.5L11 16.5 18.5 6', tip(18.8, 5.6, -54, 3.8), 'M3.5 19.5h17'],
    bake: ['M4 3.5v15a2 2 0 0 0 2 2h14.5', 'M19.5 3.5L8 9.5l5.5 6.5 6-5.5', tip(19.9, 10.1, -42, 3.6)],
    lamp: ['M4 20.5h9.5', 'M8.7 20.5L4.8 12.5l5.5-5.3', 'M10.8 12.5l7-7a4.95 4.95 0 0 0-7 7z', rays(14.3, 9, 4.6, 7, [8, 45, 82])],
    paper: [page, 'M8.5 13h7M8.5 16.5h4.5'],
  },
  time: {
    keyframe: [gem(12, 12, 8)],
    'keyframe-add': [gem(10, 13, 6.7), 'M18.5 3v6M15.5 6h6'],
    'keyframe-remove': [gem(10, 13, 6.7), 'M15.5 6h6'],
    'keyframe-next': [gem(8, 12, 5), 'M16.5 7l5 5-5 5'],
    'keyframe-previous': [gem(16, 12, 5), 'M7.5 7l-5 5 5 5'],
    play: ['M7.5 5.3v13.4a1 1 0 0 0 1.5.9l10.8-6.7a1 1 0 0 0 0-1.8L9 4.4a1 1 0 0 0-1.5.9z'],
    pause: [box(6, 4.5, 4, 15, 1.2), box(14, 4.5, 4, 15, 1.2)],
    reverse: ['M16.5 5.3v13.4a1 1 0 0 1-1.5.9L4.2 12.9a1 1 0 0 1 0-1.8L15 4.4a1 1 0 0 1 1.5.9z'],
    stop: [box(5.5, 5.5, 13, 13, 2)],
    step: ['M5 6v12l9-6z', 'M18.5 6v12'],
    'step-back': ['M19 6v12l-9-6z', 'M5.5 6v12'],
    start: ['M20.5 6.5v11L13.5 12zM13.5 6.5v11L6.5 12z', 'M3.5 6v12'],
    end: ['M3.5 6.5v11l7-5.5zM10.5 6.5v11l7-5.5z', 'M20.5 6v12'],
    loop: ['M4 11.5V10a3.5 3.5 0 0 1 3.5-3.5H19', tip(19.8, 6.5, 0, 4), 'M20 12.5V14a3.5 3.5 0 0 1-3.5 3.5H5', tip(4.2, 17.5, 180, 4)],
    speed: [arc(12, 14, 9, 160, 380), 'M12 14l4.2-5', bead(12, 14)],
    easing: ['M4.5 19.5C13 19.5 11 4.5 19.5 4.5', bead(4.5, 19.5), bead(19.5, 4.5)],
    linear: ['M4.5 19.5l15-15', bead(4.5, 19.5), bead(19.5, 4.5)],
    playhead: ['M8.5 3.5h7v4.2L12 11.2 8.5 7.7z', 'M12 11.2v9.3', 'M3.5 16h4.5M16 16h4.5'],
    timeline: ['M3.5 7h17M3.5 17h17', gem(8.5, 7, 2.3), gem(15.5, 17, 2.3)],
    compare: [box(3, 5.5, 18, 13, 2), 'M12 2.8v18.4', 'M8.8 9.8L6.5 12l2.3 2.2M15.2 9.8l2.3 2.2-2.3 2.2'],
    clock: [ring(12, 12, 8.5), 'M12 7v5l3.5 2'],
    frames: [box(3, 7.5, 13, 13, 2), 'M7 4.2h10.5a2 2 0 0 1 2 2V17', 'M8 11.5v5l4-2.5z'],
  },
  project: {
    import: ['M12 3.5V15', tip(12, 15.3, 90, 5), tray],
    export: ['M12 15V3.8', tip(12, 3.5, -90, 5), tray],
    save: ['M5.5 3.5h10.3l4.7 4.7v10.3a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2v-13a2 2 0 0 1 2-2z', 'M8 3.5v4.7h6.5V3.5M7.5 20.5v-6.7h9v6.7'],
    open: ['M3.5 18V6a2 2 0 0 1 2-2h4l2.5 3h6a2 2 0 0 1 2 2v1.5', 'M3.5 18l2.8-6.2a2 2 0 0 1 1.8-1.3h12.4a1 1 0 0 1 .9 1.4L19 18.3a2 2 0 0 1-1.9 1.2H5a1.5 1.5 0 0 1-1.5-1.5z'],
    new: [page, 'M12 11.5v6M9 14.5h6'],
    history: [arc(12.5, 12, 8, -155, 150), tip(...at(12.5, 12, 8, -157), 113), 'M12.5 7.5V12l3.2 2'],
    checkpoint: ['M5.5 21V4', 'M5.5 4.5c4.5-2.5 8 2.5 13 0v9c-5 2.5-8.5-2.5-13 0'],
    restore: [arc(12, 12.5, 8, -115, 170), tip(...at(12, 12.5, 8, -117), 153), gem(12, 12.5, 3)],
    image: [box(3.5, 4, 17, 16, 2), ring(8.8, 9, 1.6), 'M4 17l5-4 3 2.5 4-4 4.5 4'],
    model: [page, 'M12 11l3.2 1.8v3.5L12 18.2l-3.2-1.9v-3.5zM8.8 12.8l3.2 1.8 3.2-1.8M12 14.6v3.6'],
    transparent: [box(3.5, 3.5, 17, 17, 2), 'M12 3.5v17M3.5 12h17', 'M5.5 10L10 5.5M14 18.5l4.5-4.5'],
    link: ['M10 14a4 4 0 0 0 5.7 0l3.6-3.6a4 4 0 0 0-5.7-5.7L12.3 6', 'M14 10a4 4 0 0 0-5.7 0l-3.6 3.6a4 4 0 0 0 5.7 5.7l1.3-1.3'],
    chat: [bubble, 'M8 8.5h8M8 11.8h5'],
    ask: ['M10.5 5l1.7 4.8L17 11.5l-4.8 1.7L10.5 18l-1.7-4.8L4 11.5l4.8-1.7z', 'M18.5 3v4M16.5 5h4M18.5 16.5v4M16.5 18.5h4'],
  },
  inspect: {
    graph: ['M8 7l8.2 1.2M7 8.2l4 8.6M17.3 10.5l-3.7 6.5', ring(5.8, 6.2, 2.4), ring(18.4, 8.4, 2.4), ring(12.2, 18.6, 2.4)],
    dag: ['M12 7v1.5a2 2 0 0 1-1.2 1.8L7.5 11.8M12 7v1.5a2 2 0 0 0 1.2 1.8l3.3 1.5M7 15.2l3.2 2.3M17 15.2l-3.2 2.3', ring(12, 4.8, 2), ring(5.5, 13.5, 2), ring(18.5, 13.5, 2), ring(12, 19.2, 2)],
    degree: [ring(12, 12, 3), 'M3 6.5L8.8 10M3 17.5L8.8 14M15.5 12H20', tip(20.8, 12, 0, 3.4)],
    tree: [box(3.5, 3.5, 7, 5, 1.3), 'M7 8.5V17a1.5 1.5 0 0 0 1.5 1.5H13M7 12h6', box(13, 9.5, 7.5, 5, 1.3), box(13, 16, 7.5, 5, 1.3)],
    list: ['M9 6h11.5M9 12h11.5M9 18h11.5', dot(4.5, 6), dot(4.5, 12), dot(4.5, 18)],
    properties: ['M3.5 7h9M17.5 7h3M3.5 17h3M11.5 17h9', ring(15, 7, 2.5), ring(9, 17, 2.5)],
    advanced: ['M10.3 3.5h3.4l.6 2.5 2 1.2 2.5-.7 1.7 3-1.9 1.7v2.4l1.9 1.7-1.7 3-2.5-.7-2 1.2-.6 2.5h-3.4l-.6-2.5-2-1.2-2.5.7-1.7-3 1.9-1.7v-2.4L3.5 9.5l1.7-3 2.5.7 2-1.2z', ring(12, 12.2, 2.7)],
    gpu: [box(6, 6, 12, 12, 2), box(9.7, 9.7, 4.6, 4.6, .8), 'M9.5 3v3M14.5 3v3M9.5 18v3M14.5 18v3M3 9.5h3M3 14.5h3M18 9.5h3M18 14.5h3'],
    stats: ['M3.5 20.5h17', 'M6.5 17v-4M11 17V8M15.5 17v-6M20 17V4.5'],
    quality: ['M7.5 4.5h9l4 5.5L12 20.5 3.5 10z', 'M3.5 10h17M9 10l3 10M15 10l-3 10M9 10l3-5.5L15 10'],
    lightweight: ['M19.5 4.5c-8 0-13 4-13 9.5 0 1.5.5 2.7 1.2 3.5 7.3.8 12-4 11.8-13z', 'M4 20.5c2-5 5-8 9.5-10.5'],
    'reduce-motion': [ring(15, 12, 5.5), 'M3 8.5h4M3 15.5h4', 'M13.3 10v4M16.7 10v4'],
    keyboard: [box(2.8, 6, 18.4, 12, 2), dot(6.5, 10), dot(10.2, 10), dot(13.8, 10), dot(17.5, 10), 'M8 14h8'],
    search: [ring(10.5, 10.5, 6.5), 'M15.3 15.3L20.5 20.5'],
    help: [ring(12, 12, 8.5), 'M9.5 9.8a2.6 2.6 0 1 1 3.7 2.3c-.8.4-1.2.9-1.2 1.7', dot(12, 16.7)],
    info: [ring(12, 12, 8.5), 'M12 11.5v5', dot(12, 7.8)],
    warning: ['M10.4 4.7L3.2 17.5A1.8 1.8 0 0 0 4.8 20.2h14.4a1.8 1.8 0 0 0 1.6-2.7L13.6 4.7a1.8 1.8 0 0 0-3.2 0z', 'M12 9.5v4', dot(12, 16.8)],
  },
  panel: {
    'panel-left': [box(3, 4.5, 18, 15, 2), 'M9 4.5v15'],
    'panel-right': [box(3, 4.5, 18, 15, 2), 'M15 4.5v15'],
    'panel-bottom': [box(3, 4.5, 18, 15, 2), 'M3 14h18'],
    check: ['M4.5 12.8l5 5L19.5 6.5'],
    close: ['M5.5 5.5l13 13M18.5 5.5l-13 13'],
    plus: ['M12 4.5v15M4.5 12h15'],
    minus: ['M4.5 12h15'],
    more: [bead(5, 12), bead(12, 12), bead(19, 12)],
    'chevron-right': ['M9 5.5l6.5 6.5L9 18.5'],
    'chevron-left': ['M15 5.5L8.5 12l6.5 6.5'],
    'chevron-down': ['M5.5 9l6.5 6.5L18.5 9'],
    'chevron-up': ['M5.5 15L12 8.5l6.5 6.5'],
    back: ['M20 12H4.5', tip(4, 12, 180, 6.5)],
    busy: [rays(12, 12, 5, 8.5, eight)],
  },
};

const paths = new Map();
for (const set of Object.values(sets)) for (const [name, list] of Object.entries(set)) paths.set(name, Object.freeze(list.slice()));

// Other words the panels, kinds and messages use for the same drawing.
const same = {
  pointer: 'select', hand: 'pan', 'zoom-in': 'zoom', home: 'reset', 'reset-view': 'reset', 'frame-selection': 'frame', fit: 'frame-all', focal: 'lens', fov: 'lens',
  translate: 'move', magnet: 'snap', axis: 'axes', visible: 'show', eye: 'show', hidden: 'hide', 'eye-off': 'hide', delete: 'remove', trash: 'remove', copy: 'duplicate', edit: 'rename', pencil: 'rename', wrench: 'repair',
  cube: 'object', csg: 'subtract', difference: 'subtract', bezier: 'curve', path: 'curve', bsp: 'slice', wireframe: 'wire', cloud: 'points', pointcloud: 'points', tessellation: 'tessellate', faces: 'face', culled: 'backface',
  finish: 'material', bulb: 'light', key: 'keyframe', alpha: 'opacity', rough: 'roughness', map: 'texture', env: 'environment', pixels: 'pixel', aa: 'antialias', mip: 'mipmap', composite: 'layers', trace: 'ray', 'ray-trace': 'ray', radiosity: 'bake', artifact: 'paper', dof: 'focus',
  'add-key': 'keyframe-add', 'remove-key': 'keyframe-remove', 'next-key': 'keyframe-next', 'previous-key': 'keyframe-previous', 'step-forward': 'step', 'play-reverse': 'reverse', ease: 'easing', time: 'clock', sequence: 'frames',
  folder: 'open', download: 'import', upload: 'export', revisions: 'history', flag: 'checkpoint', png: 'image', glb: 'model', ai: 'ask', sparkle: 'ask',
  relations: 'graph', nodes: 'graph', inspector: 'properties', sliders: 'properties', settings: 'advanced', diagnostics: 'stats', still: 'reduce-motion', quiet: 'reduce-motion', shortcuts: 'keyboard', high: 'quality', leaf: 'lightweight',
  add: 'plus', accept: 'check', done: 'check', reject: 'close', cancel: 'close', error: 'warning', menu: 'more', spinner: 'busy',
};
const unknown = Object.freeze([corners, dot(12, 12)]);
const find = name => typeof name !== 'string' ? undefined : paths.get(name) || (Object.prototype.hasOwnProperty.call(same, name) ? paths.get(same[name]) : undefined);

// Drawn names by group, without the other words.
export const iconSets = Object.freeze(Object.fromEntries(Object.entries(sets).map(([k, v]) => [k, Object.freeze(Object.keys(v))])));
export const iconNames = Object.freeze([...paths.keys()]);
export const iconAliases = Object.freeze({ ...same });
export const iconBox = '0 0 24 24';
export function hasIcon(name) { return find(name) !== undefined; }
// Path strings for one icon. An unknown name gives a neutral empty frame, never an error in the middle of a panel.
export function icon(name) { return find(name) || unknown; }
