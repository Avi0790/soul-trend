// A pair of sunglasses built from code, so there is no model file to download. Units are centimetres.
import {
  BufferGeometry, Color, CylinderGeometry, DoubleSide, Float32BufferAttribute, Group, Mesh, MeshPhysicalMaterial,
  MeshStandardMaterial,
} from 'three';

// w, h: half the lens size. n: 2 is an oval, higher is squarer. rim: width of the frame. brow: extra height on top.
const STYLES = {
  square: { w: 2.55, h: 1.95, n: 3, taper: 0.2, rim: 0.42, brow: 0.34, cx: 3.25 },
  round: { w: 2.3, h: 2.2, n: 2.1, taper: 0.03, rim: 0.28, brow: 0.04, cx: 3.05 },
  slim: { w: 2.75, h: 1.25, n: 2.7, taper: 0.22, rim: 0.36, brow: 0.2, cx: 3.35 },
};
const CURVE = 0.024; // how much the front wraps around the face
const DEPTH = 0.27;

// A point on the lens outline (grow = 0) or the outside of the frame (grow = rim)
function outline(spec, side, t, grow) {
  const c = Math.cos(t), s = Math.sin(t);
  const x = Math.sign(c) * Math.abs(c) ** (2 / spec.n);
  const y = Math.sign(s) * Math.abs(s) ** (2 / spec.n);
  const narrow = 1 - spec.taper * (1 - y) * 0.5;
  const brow = y > 0 ? spec.brow * (grow / spec.rim) * y * (0.35 + 0.65 * Math.max(0, x)) : 0;
  return [side * (spec.cx + x * (spec.w + grow) * narrow), y * (spec.h + grow) + brow + x * 0.14];
}
const wrap = (x) => -CURVE * x * x;

function surface(rows, columns, point, { closeRows = false, closeColumns = true, colors = null } = {}) {
  const position = [], index = [], color = [];
  for (let i = 0; i < rows; i++) {
    for (let j = 0; j < columns; j++) {
      position.push(...point(i, j));
      if (colors) color.push(...colors(i, j));
    }
  }
  for (let i = 0; i < (closeRows ? rows : rows - 1); i++) {
    for (let j = 0; j < (closeColumns ? columns : columns - 1); j++) {
      const a = i * columns + j, b = i * columns + ((j + 1) % columns);
      const c = ((i + 1) % rows) * columns + j, d = ((i + 1) % rows) * columns + ((j + 1) % columns);
      index.push(a, c, b, b, c, d);
    }
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new Float32BufferAttribute(position, 3));
  if (colors) geometry.setAttribute('color', new Float32BufferAttribute(color, 4));
  geometry.setIndex(index);
  geometry.computeVertexNormals();
  return geometry;
}

// A bar with softly rounded edges: section(i) gives its centre and its two half-widths (as vectors) at each step
function bar(rows, section, closeRows = false) {
  const columns = 28, square = 2 / 3.6;
  return surface(rows, columns, (i, j) => {
    const { at, u, v } = section(i);
    const t = (j / columns) * Math.PI * 2, c = Math.cos(t), s = Math.sin(t);
    const a = Math.sign(c) * Math.abs(c) ** square, b = Math.sign(s) * Math.abs(s) ** square;
    return [0, 1, 2].map((k) => at[k] + u[k] * a + v[k] * b);
  }, { closeRows });
}

function rimGeometry(spec, side) {
  const rows = 128;
  return bar(rows, (i) => {
    const t = side * (i / rows) * Math.PI * 2;
    const inner = outline(spec, side, t, -0.03), outer = outline(spec, side, t, spec.rim);
    const x = (inner[0] + outer[0]) / 2, y = (inner[1] + outer[1]) / 2;
    const tilt = -2 * CURVE * x;
    const du = (outer[0] - inner[0]) / 2;
    return { at: [x, y, wrap(x)], u: [du, (outer[1] - inner[1]) / 2, du * tilt], v: [-tilt * DEPTH, 0, DEPTH] };
  }, true);
}

// Slightly domed, darker at the top than at the bottom
function lensGeometry(spec, side) {
  const rings = 14, around = 96;
  return surface(rings, around, (i, j) => {
    const r = i / (rings - 1);
    const [ox, oy] = outline(spec, side, side * (j / around) * Math.PI * 2, 0.06);
    const x = side * spec.cx + (ox - side * spec.cx) * r, y = oy * r;
    return [x, y, wrap(x) + 0.16 * (1 - r * r)];
  }, {
    colors: (i, j) => {
      const y = outline(spec, side, side * (j / around) * Math.PI * 2, 0)[1] * (i / (rings - 1)) / spec.h;
      return [1, 1, 1, 0.86 + 0.12 * y];
    },
  });
}

function bridgeGeometry(spec) {
  const rows = 24, reach = spec.cx - spec.w * (1 - spec.taper * 0.2) - spec.rim * 0.5;
  return bar(rows, (i) => {
    const x = -reach + (2 * reach * i) / (rows - 1), k = (x / reach) ** 2;
    const top = 1.06 - 0.12 * k, bottom = 0.62 - 0.5 * k;
    return { at: [x, spec.h * 0.2 + (top + bottom) / 2 - 0.15, wrap(x)], u: [0, (top - bottom) / 2, 0], v: [0, 0, DEPTH * 0.94] };
  });
}

// Runs back from the hinge, then drops behind the ear. Drawn along -z; the ends close to a point.
function armGeometry() {
  const rows = 60;
  return bar(rows, (i) => {
    const s = i / (rows - 1), bendAt = 0.7;
    const past = Math.max(0, (s - bendAt) / (1 - bendAt));
    const angle = past ** 1.2 * 1.05;
    const z = -14 * Math.min(s, bendAt) - 4.2 * past * Math.cos(angle * 0.55);
    const y = -0.35 * s - 4.2 * past * Math.sin(angle * 0.62);
    const end = Math.sqrt(Math.max(0, 1 - Math.max(0, (s - 0.965) / 0.035) ** 2)) * Math.min(1, 0.6 + s * 40);
    const height = (0.5 - 0.24 * Math.min(1, s * 1.5) + 0.1 * past) * end;
    return { at: [0, y, z], u: [0, height * Math.cos(angle), -height * Math.sin(angle)], v: [0.16 * end, 0, 0] };
  });
}

export function makeGlasses({ style = 'square', frame = '#101010', lens = '#17191c', metal = '#e0a92a' } = {}) {
  const spec = STYLES[style];
  const whole = new Group(), glasses = new Group();
  glasses.position.z = 6; // turn around the middle of the pair, not the lenses
  whole.add(glasses);
  const acetate = new MeshPhysicalMaterial({
    color: frame, roughness: 0.28, clearcoat: 1, clearcoatRoughness: 0.06, side: DoubleSide,
  });
  const gold = new MeshStandardMaterial({ color: metal, metalness: 1, roughness: 0.25 });
  const tint = new MeshPhysicalMaterial({
    color: lens, roughness: 0.05, clearcoat: 1, clearcoatRoughness: 0.02, envMapIntensity: 1.4,
    transparent: true, vertexColors: true, side: DoubleSide,
  });
  const add = (geometry, material, parent = glasses) => {
    const part = new Mesh(geometry, material);
    part.castShadow = true;
    parent.add(part);
    return part;
  };

  add(bridgeGeometry(spec), acetate);
  for (const side of [-1, 1]) {
    add(rimGeometry(spec, side), acetate);
    add(lensGeometry(spec, side), tint).renderOrder = 1;

    const [edge, height] = outline(spec, side, side > 0 ? 0.42 : 0.42, spec.rim);
    const x = edge - side * 0.02, z = wrap(edge);
    const corner = new Group();
    corner.position.set(x, height, z);
    glasses.add(corner);
    // The block that joins the frame to the arm, with two gold pins
    add(bar(16, (i) => {
      const s = i / 15, end = Math.sqrt(Math.max(0, 1 - Math.max(0, (s - 0.8) / 0.2) ** 2));
      return { at: [side * (-0.35 + s * 0.62), 0, 0.02 - s * s * 0.25], u: [0, 0.47 * (0.35 + 0.65 * end), 0], v: [0, 0, DEPTH * (0.4 + 0.65 * end)] };
    }), acetate, corner);
    for (const dy of [-0.17, 0.17]) {
      const pin = add(new CylinderGeometry(0.075, 0.075, 0.06, 20), gold, corner);
      pin.rotation.x = Math.PI / 2;
      pin.position.set(side * -0.02, dy, DEPTH + 0.06);
    }
    const arm = add(armGeometry(), acetate, corner);
    arm.position.set(side * 0.1, 0, -0.05);
    arm.rotation.y = side * 0.03;
  }

  whole.userData.setLens = (color) => tint.color.copy(new Color(color));
  return whole;
}
