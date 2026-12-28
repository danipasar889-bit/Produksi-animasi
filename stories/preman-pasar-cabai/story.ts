import { story } from "@engine/story";
import type { CharSpec } from "@engine/character";
import { hud } from "@engine/hud";
import { kam } from "@engine/adegan";
import WORDS from "./words.json";
import {
  BASKOM,
  EMBER_POS,
  KOIN_MEJA,
  MIKRO_KOIN,
  PETI_POS,
  setPasarKosong,
  setPasarMikro,
  setPasarPagi,
  setPasarRusuh,
} from "./dunia";

const LINES = [
  "Dia merendam semua koin hasil dagangannya",
  "di dalam baskom ulekan cabai rawit.",
  "Masalahnya, tiap pagi preman pasar datang",
  "merampas seluruh uang di lapaknya.",
  "Pedagang sebelah ngakak,",
  "\"Bro, uang bau sambal nggak bakal bikin dia takut!\"",
  "Dia diam saja, lalu menumpuk koin kering itu tepat di pinggir meja.",
  "Sebentar kemudian, preman pasar melangkah masuk sambil menendang peti kayu.",
  "Ia menyeringai, lalu menyambar seluruh koin itu pakai tangan kosong.",
  "Baru melangkah dua meter,",
  "preman itu mengusap keringat di matanya.",
  "Soalnya, minyak cabai tak terlihat",
  "sudah menempel lengket di jarinya.",
  "Seketika ia menjerit kepanasan,",
  "menabrak ember ikan, lalu semua koinnya berhamburan!",
];

const H = hud(
  WORDS,
  LINES,
  {
    koin: ["#f5c038", "#231a18"],
    koinnya: ["#f5c038", "#231a18"],
    cabai: ["#e03224", "#ffffff"],
    rawit: ["#e03224", "#ffffff"],
    sambal: ["#e03224", "#ffffff"],
    preman: ["#d63a2a", "#ffffff"],
    merampas: ["#d63a2a", "#ffffff"],
    menendang: ["#ff8c24", "#231a18"],
    menyambar: ["#ff8c24", "#231a18"],
    minyak: ["#ff4518", "#ffffff"],
    lengket: ["#ff4518", "#ffffff"],
    kepanasan: ["#ff3212", "#ffffff"],
    menjerit: ["#ff3212", "#ffffff"],
    berhamburan: ["#f5c038", "#231a18"],
  },
  { cta: false }
);
const { W } = H;

const INK = "#1c1820";

const drawKoin = (g: CanvasRenderingContext2D) => {
  const coords: [number, number, number][] = [
    [-26, -24, 24],
    [22, -32, 22],
    [-8, -56, 23],
    [6, -12, 25],
    [-22, -48, 19],
  ];
  for (const [cx, cy, r] of coords) {
    g.fillStyle = "#f5c038";
    g.strokeStyle = INK;
    g.lineWidth = 6;
    g.beginPath();
    g.arc(cx, cy, r, 0, Math.PI * 2);
    g.fill();
    g.stroke();
    g.strokeStyle = "#ffe89a";
    g.lineWidth = 3;
    g.beginPath();
    g.arc(cx, cy, r * 0.62, 0, Math.PI * 2);
    g.stroke();
  }
};

const drawUlekanCabai = (g: CanvasRenderingContext2D) => {
  g.strokeStyle = INK;
  g.lineWidth = 6;
  g.fillStyle = "#7d7b7e";
  g.beginPath();
  g.roundRect(-18, -118, 36, 114, 16);
  g.fill();
  g.stroke();
  g.fillStyle = "#e0301e";
  g.beginPath();
  g.ellipse(-10, -112, 26, 16, -0.3, 0, Math.PI * 2);
  g.fill();
  g.stroke();
  g.fillStyle = "#ff6a26";
  g.beginPath();
  g.arc(14, -98, 9, 0, Math.PI * 2);
  g.fill();
  g.stroke();
};

const drawTanganCabai = (g: CanvasRenderingContext2D, t: number) => {
  const drip = Math.sin(t * 7) * 6;
  g.strokeStyle = INK;
  g.lineWidth = 7;
  g.fillStyle = "#fffaf2";
  g.beginPath();
  g.roundRect(-34, -82, 68, 76, 28);
  g.fill();
  g.stroke();
  const fingers: [number, number][] = [
    [-26, -126],
    [-8, -142],
    [12, -138],
    [28, -122],
  ];
  for (const [fx, fy] of fingers) {
    g.fillStyle = "#fffaf2";
    g.beginPath();
    g.roundRect(fx - 9, fy, 18, 62, 9);
    g.fill();
    g.stroke();
    g.fillStyle = "#ff3814";
    g.beginPath();
    g.arc(fx, fy + 8, 12, 0, Math.PI * 2);
    g.fill();
    g.stroke();
  }
  g.fillStyle = "#ff4b1a";
  g.beginPath();
  g.ellipse(12, -52 + drip, 9, 14, 0, 0, Math.PI * 2);
  g.fill();
  g.stroke();
  g.fillStyle = "#ffe8c4";
  g.beginPath();
  g.arc(-10, -136, 4.5, 0, Math.PI * 2);
  g.arc(10, -132, 4.5, 0, Math.PI * 2);
  g.fill();
};

const cast: Record<string, CharSpec> = {
  sari: {
    scale: 1,
    gloves: true,
    blush: true,
    hair: { style: "bun", color: "#231814" },
    face: { lashes: true },
    shoes: { kind: "sandal", color: "#c94c38" },
    limbs: "#2a2630",
    body: {
      color: "#1ea896",
      shape: "bean",
      w: 222,
      h: 300,
      fabric: "cotton",
      details: [
        { t: "apron", color: "#fff0d0" },
        { t: "collar", color: "#f6d570" },
      ],
    },
  } as any,
  budi: {
    scale: 0.98,
    gloves: true,
    blush: true,
    hat: { type: "cap", color: "#2a5caa" },
    face: { mustache: "thin" },
    shoes: { kind: "sandal", color: "#5b4232" },
    limbs: "#2a2630",
    body: {
      color: "#f4b942",
      shape: "bean",
      w: 228,
      h: 302,
      fabric: "cotton",
      details: [
        { t: "stripes", color: "#2a5caa", n: 4 },
        { t: "pocket", side: "left" },
      ],
    },
  } as any,
  preman: {
    scale: 1.12,
    gloves: true,
    blush: false,
    hair: { style: "spiky", color: "#1a1618" },
    hat: { type: "headband", color: "#d62828" },
    face: { mustache: "walrus" },
    shoes: { kind: "boot", color: "#3d281f" },
    limbs: "#22222c",
    body: {
      color: "#2b2d38",
      shape: "box",
      w: 256,
      h: 326,
      fabric: "leather",
      details: [
        { t: "belt", color: "#5c3d28", buckle: "#f0c040" },
        { t: "buttons", color: "#f0c040", n: 3 },
      ],
    },
  } as any,
  warga1: {
    scale: 0.94,
    hair: { style: "bob", color: "#2e221e" },
    shoes: { kind: "sandal", color: "#8c5238" },
    limbs: "#2d2a34",
    body: { color: "#c97b84", shape: "dress", w: 214, h: 292, fabric: "cotton" },
  } as any,
  warga2: {
    scale: 0.98,
    hat: { type: "brim", color: "#c4a26a" },
    shoes: { kind: "sandal", color: "#4a3b2c" },
    limbs: "#2d2a34",
    body: { color: "#4f7aa3", shape: "bean", w: 220, h: 298, fabric: "cotton" },
  } as any,
};

export default story({
  title: "Preman Pasar Cabai",
  thing: "koin",
  ink: 0,
  ao: 1,
  gate: "reel",
  dof: { range: 1.35, bokeh: 1.45 },
  film: { blur: 0.85, grain: 0.05 },
  captions: false,
  hud: (g, w, h, T) => H.teks(g, w, h, T),
  cast,
  props: {
    ...H.props,
    koin: drawKoin,
    ulekanCabai: drawUlekanCabai,
    tanganCabai: drawTanganCabai,
  },
  sets: {
    "pasar:pagi": setPasarPagi,
    "pasar:kosong": setPasarKosong,
    "pasar:rusuh": setPasarRusuh,
    "pasar:mikro": setPasarMikro,
  },
  shots: [
    {
      say: LINES[0],
      set: "pasar:pagi",
      light: "fajar",
      thing: BASKOM,
      sfx: [["koin", "clink", 0.75]],
      actors: {
        sari: {
          at: [0, 0, -1.92],
          facing: 8,
          pose: [[0, "hold"], [W(0, "merendam"), "work"]],
          face: [[0, "calm"], [W(0, "koin"), "happy"]],
          holdR: [[0, "koin"], [W(0, "hasil"), "ulekanCabai"]],
        },
        warga1: { at: [-3.4, 0, -3.5], facing: 18, pose: "idle", face: "calm" },
        warga2: { at: [3.2, 0, -3.7], facing: -24, pose: "relaxed", face: "calm" },
      } as any,
      cam: kam.pikat([0.05, 1.55, -1.05], 3.45, { angle: 6, move: "push", amount: 0.65, lens: 26 }),
    },
    {
      say: LINES[1],
      set: "pasar:pagi",
      light: "fajar",
      thing: BASKOM,
      fx: [{ kind: "splash", at: "baskom", pos: BASKOM, size: 0.48, color: "#e03a26", sound: false }],
      actors: {
        sari: {
          at: [0, 0, -1.92],
          facing: 6,
          pose: "work",
          face: "happy",
          holdR: "ulekanCabai",
        },
      } as any,
      cam: { type: "insert", on: BASKOM, size: 0.86, height: "top", angle: 12, move: "push", amount: 0.45 },
    },
    {
      say: LINES[2],
      set: "pasar:pagi",
      light: "fajar",
      actors: {
        preman: {
          at: [[0, [-2.25, 0, 0.35]], [2.4, [-0.82, 0, 0.25]]] as any,
          facing: [[0, 62], [1.6, 36]],
          pose: [[0, "stomp"], [W(2, "preman"), "proud"]],
          face: "angry",
        },
        sari: {
          at: [0.18, 0, -1.92],
          facing: -18,
          pose: "recoil",
          face: "surprised",
        },
      } as any,
      cam: { type: "insert", on: [-0.35, 1.38, -0.8], size: 2.85, height: "low", angle: -10, move: "push", amount: 0.45 },
    },
    {
      say: LINES[3],
      set: "pasar:pagi",
      light: "fajar",
      thing: KOIN_MEJA,
      sfx: [["merampas", "rustle", 0.65]],
      actors: {
        preman: {
          at: [-0.28, 0, -0.22],
          facing: -16,
          pose: [[0, "reach"], [W(3, "uang"), "hold"]],
          face: { eyes: "lid", brows: "angry", mouth: "grin" },
          holdR: [[0, ""], [W(3, "uang"), "koin"]],
        },
        sari: {
          at: [0.22, 0, -1.92],
          facing: -20,
          pose: "handsUp",
          face: "sad",
        },
      } as any,
      cam: { type: "two", on: "preman", with: "sari", angle: 22, move: "push", amount: 0.45 },
    },
    {
      say: LINES[4],
      set: "pasar:pagi",
      light: "fajar",
      actors: {
        budi: {
          at: [-1.58, 0, -0.35],
          facing: 34,
          pose: [[0, "point"], [W(4, "ngakak"), "cheer"]],
          face: { eyes: "happy", brows: "up", mouth: "grin" },
          shake: 0.35,
          hop: [W(4, "ngakak"), 0.08],
          talk: [[W(4, "ngakak"), 1.75]],
        },
        sari: {
          at: [0, 0, -1.92],
          facing: -34,
          pose: "hips",
          face: "unimpressed",
        },
      } as any,
      cam: { type: "close", on: "budi", angle: -10, move: "punch", amount: 0.55 },
    },
    {
      say: LINES[5],
      set: "pasar:pagi",
      light: "fajar",
      thing: BASKOM,
      actors: {
        budi: {
          at: [-1.58, 0, -0.35],
          facing: 30,
          pose: [[0, "point"], [W(5, "sambal"), "shrug"], [W(5, "takut"), "wave"]],
          face: [[0, "happy"], [W(5, "bakal"), "unimpressed"]],
          talk: [[0.0, 3.2]],
        },
        sari: {
          at: [0, 0, -1.92],
          facing: -24,
          pose: "crossed",
          face: "unimpressed",
        },
      } as any,
      cam: {
        path: [
          { type: "two", on: "budi", with: "sari", angle: -8, height: "eye" },
          { type: "insert", on: BASKOM, size: 1.05, angle: 6, height: "high", at: "sambal", travel: 0.55 },
          { type: "medium", on: "budi", angle: -12, height: "eye", at: "takut", travel: 0.5 },
        ],
      },
    },
    {
      say: LINES[6],
      set: "pasar:pagi",
      light: "fajar",
      thing: KOIN_MEJA,
      sfx: [["menumpuk", "clink", 0.75]],
      actors: {
        sari: {
          at: [0.25, 0, -1.92],
          facing: 10,
          pose: [[0, "idle"], [W(6, "menumpuk"), "work"]],
          face: [[0, "calm"], [W(6, "kering"), { eyes: "lid", brows: "one", mouth: "smirk" }]],
          holdR: [[0, "koin"], [W(6, "pinggir"), ""]],
        },
      } as any,
      cam: {
        path: [
          { type: "close", on: "sari", angle: 8, height: "eye" },
          { type: "insert", on: KOIN_MEJA, size: 0.74, angle: 16, height: "high", at: "menumpuk", travel: 0.65 },
          { type: "insert", on: KOIN_MEJA, size: 0.62, angle: 4, height: "eye", at: "pinggir", travel: 0.55 },
        ],
      },
    },
    {
      say: LINES[7],
      set: "pasar:pagi",
      light: "fajar",
      jolt: ["menendang", 0.55],
      sfx: [["menendang", "thud", 0.95]],
      fx: [{ kind: "debris", at: "menendang", pos: [-0.92, 0.35, 0.75], size: 0.9, color: "#c89a66", sound: false }],
      actors: {
        preman: {
          at: [[0, [-2.35, 0, 0.72]], [W(7, "menendang"), [-1.18, 0, 0.72]], [4.5, [-0.65, 0, 0.55]]] as any,
          facing: [[0, 68], [3.5, 42]],
          pose: [[0, "stomp"], [W(7, "menendang"), "run"]],
          face: [[0, "angry"], [W(7, "menendang"), { eyes: "lid", brows: "angry", mouth: "grin" }]],
        },
        sari: {
          at: [0.25, 0, -1.92],
          facing: -28,
          pose: "idle",
          face: "calm",
        },
      } as any,
      update: (t, k) => {
        const peti = k.group.getObjectByName("petiKayu");
        if (!peti) return;
        const t0 = W(7, "menendang");
        if (t >= t0) {
          const u = Math.min(1, (t - t0) / 1.1);
          peti.position.set(
            PETI_POS[0] + u * 2.15,
            PETI_POS[1] + Math.sin(u * Math.PI) * 0.95,
            PETI_POS[2] + u * 0.85
          );
          peti.rotation.set(u * 2.8, u * 1.4, -u * 3.5);
        } else {
          peti.position.set(...PETI_POS);
          peti.rotation.set(0, 0, 0);
        }
      },
      cam: {
        path: [
          { type: "medium", on: "preman", angle: -18, height: "floor" },
          { type: "insert", on: [-0.85, 0.36, 0.75], size: 1.55, angle: 12, height: "low", at: "peti", travel: 0.45 },
        ],
      },
    },
    {
      say: LINES[8],
      set: "pasar:pagi",
      light: "fajar",
      thing: KOIN_MEJA,
      sfx: [["menyambar", "clink", 0.85]],
      actors: {
        preman: {
          at: [[0, [0.38, 0, -0.35]], [W(8, "menyambar"), [0.46, 0, -0.45]]] as any,
          facing: [[0, -12], [W(8, "menyambar"), -20]],
          pose: [[0, "proud"], [W(8, "menyambar"), "reach"], [W(8, "kosong"), "hold"]],
          face: { eyes: "lid", brows: "angry", mouth: "grin" },
          holdR: [[0, ""], [W(8, "koin"), "koin"]],
        },
        sari: {
          at: [-0.15, 0, -1.92],
          facing: 18,
          pose: "crossed",
          face: { eyes: "lid", brows: "one", mouth: "smirk" },
        },
      } as any,
      update: (t, k) => {
        const tumpuk = k.group.getObjectByName("koinTumpuk");
        if (tumpuk) tumpuk.visible = t < W(8, "koin");
      },
      cam: {
        path: [
          { type: "close", on: "preman", angle: -14, height: "eye" },
          { type: "insert", on: KOIN_MEJA, size: 0.88, angle: 12, height: "high", at: "koin", travel: 0.5 },
        ],
      },
    },
    {
      say: LINES[9],
      set: "pasar:kosong",
      light: "fajar",
      actors: {
        preman: {
          at: [[0, [-0.35, 0, 0.28]], [1.65, [0.42, 0, 0.28]]] as any,
          facing: 52,
          pose: "relaxed",
          face: "happy",
          holdL: "koin",
        },
        sari: {
          at: [0, 0, -1.92],
          facing: 18,
          pose: "crossed",
          face: "calm",
        },
      } as any,
      cam: { type: "full", on: "preman", angle: 10, height: "eye", move: "drift", amount: 0.55 },
    },
    {
      say: LINES[10],
      set: "pasar:kosong",
      light: "fajar",
      sfx: [["mengusap", "rustle", 0.6]],
      actors: {
        preman: {
          at: [0.42, 0, 0.28],
          facing: 12,
          pose: [[0, "relaxed"], [W(10, "mengusap"), "rubEyes"]],
          face: [
            [0, "calm"],
            [W(10, "mengusap"), { eyes: "shut", brows: "up", mouth: "flat", extra: ["sweat"] }],
            [W(10, "matanya"), { eyes: "shut", brows: "angry", mouth: "grimace", extra: ["sweat"] }],
          ] as any,
          holdL: "koin",
        },
      } as any,
      cam: { type: "close", on: "preman", angle: -12, height: "eye", move: "push", amount: 0.58 },
    },
    {
      say: LINES[11],
      set: "pasar:mikro",
      light: "emas",
      thing: MIKRO_KOIN,
      actors: {},
      cam: { type: "insert", on: MIKRO_KOIN, size: 1.48, angle: 14, height: "eye", move: "push", amount: 0.55 },
    },
    {
      say: LINES[12],
      set: "pasar:kosong",
      light: "emas",
      thing: [0.65, 1.15, 0.15],
      actors: {
        preman: {
          at: [0.42, 0, 0.28],
          facing: 4,
          pose: "holdUp",
          face: "shocked",
          holdR: "tanganCabai",
          holdL: "koin",
        },
      } as any,
      cam: { type: "insert", on: "preman:handR", size: 0.85, angle: -8, height: "eye", move: "push", amount: 0.45 },
    },
    {
      say: LINES[13],
      set: "pasar:kosong",
      light: "senja",
      jolt: ["menjerit", 0.7],
      fx: [
        { kind: "fire", at: "menjerit", pos: [0.42, 1.68, 0.15], size: 0.72, color: "#ff5a1a", sound: false },
        { kind: "lines", at: "menjerit", pos: [0.42, 1.4, 0.28], size: 1.0, sound: false },
      ],
      actors: {
        preman: {
          at: [0.42, 0, 0.28],
          facing: -4,
          pose: [[0, "startle"], [W(13, "kepanasan"), "handsUp"]],
          face: { eyes: "wide", brows: "angry", mouth: "scream", extra: ["sweat"] },
          shake: 0.85,
          hop: [W(13, "menjerit"), 0.18],
          holdL: "koin",
        },
      } as any,
      cam: { type: "ecu", on: "preman", angle: 6, move: "crash", amount: 0.65 },
    },
    {
      say: LINES[14],
      set: "pasar:rusuh",
      light: "fajar",
      thing: [1.28, 0.14, 0.35],
      jolt: ["menabrak", 0.75],
      sfx: [["menabrak", "crash", 0.95]],
      fx: [
        { kind: "splash", at: "ember", pos: [1.58, 0.35, 0.32], size: 0.95, color: "#90d5f5", sound: false },
        { kind: "impact", at: "menabrak", pos: [1.35, 0.55, 0.32], size: 0.85, sound: false },
      ],
      actors: {
        preman: {
          at: [[0, [0.55, 0, 0.3]], [W(14, "ember"), [1.28, 0, 0.34]], [2.5, [1.05, 0, 0.42]]] as any,
          facing: [[0, 62], [1.2, 20]],
          pose: [[0, "run"], [W(14, "ember"), "recoil"], [W(14, "berhamburan"), "crouch"]],
          face: "dizzy",
          shake: 0.7,
          hop: [W(14, "ember"), 0.2],
          holdL: [[0, "koin"], [W(14, "berhamburan"), ""]],
        },
        sari: {
          at: [0, 0, -1.92],
          facing: 24,
          pose: "cheer",
          face: "joy",
        },
        budi: {
          at: [-1.58, 0, -0.35],
          facing: 46,
          pose: "point",
          face: { eyes: "happy", brows: "up", mouth: "grin" },
        },
      } as any,
      update: (t, k) => {
        const hambur = k.group.getObjectByName("koinHambur");
        if (!hambur) return;
        const t0 = W(14, "berhamburan");
        if (t >= t0) {
          const u = Math.min(1, (t - t0) / 0.65);
          hambur.visible = true;
          hambur.children.forEach((c) => {
            const { ax, az, rr, spin } = c.userData;
            if (ax === undefined) return;
            const d = rr * u;
            c.position.set(EMBER_POS[0] - 0.32 + ax * d, 0.015 + Math.sin(u * Math.PI) * 0.48, EMBER_POS[2] + az * d * 0.75);
            c.rotation.x = u * spin;
          });
        }
      },
      cam: { type: "insert", on: [0.65, 1.08, -0.25], size: 3.15, angle: -8, height: "eye", move: "punch", amount: 0.55 },
    },
  ],
});
