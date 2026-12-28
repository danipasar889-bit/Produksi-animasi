import * as THREE from "three";
import type { Kit, V3 } from "@engine/kit";
import { rng } from "@engine/materials";
import { foto, pakaiFoto } from "@engine/foto";
import { ridge, rope, solid } from "@engine/world";
import { kelapa, langit, padi } from "@engine/real/sawah";
import { genangan, lampuHias } from "@engine/real/kampung";
import { batang, bohlam, cloth, font, gumpal, HDR, kain, langitPadat, tabur, tulis, type Bo, type T1 } from "@engine/alat";

pakaiFoto([
  "cobblestone_floor_08",
  "gravel_concrete_03",
  "wood_planks_dirt",
  "wood_planks_grey",
  "corrugated_iron",
  "red_brick_03",
  "painted_plaster_wall",
  "rust_coarse_01",
  "mossy_rock",
]);

export const BASKOM: V3 = [-0.46, 0.94, -1.08];
export const KOIN_MEJA: V3 = [0.58, 0.86, -0.94];
export const PETI_POS: V3 = [-0.95, 0.22, 0.75];
export const EMBER_POS: V3 = [1.58, 0.0, 0.32];
export const MIKRO_KOIN: V3 = [0, 1.4, -0.4];

type ModePasar = "pagi" | "kosong" | "rusuh";

function koinMat() {
  return new THREE.MeshStandardMaterial({
    color: "#f5c038",
    metalness: 0.86,
    roughness: 0.22,
    emissive: "#4a2f00",
    emissiveIntensity: 0.22,
  });
}

function koinPerakMat() {
  return new THREE.MeshStandardMaterial({
    color: "#d8dee6",
    metalness: 0.82,
    roughness: 0.26,
  });
}

function buatMeja(k: Kit, p: V3, w: number, d: number, tint: string, parent?: THREE.Group) {
  const g = new THREE.Group();
  g.position.set(...p);
  (parent || k.group).add(g);
  const kayuTop = foto("wood_planks_dirt", { m: 0.95, gain: 1.85, tint, relief: 1.4, own: true });
  const kayuKaki = foto("wood_planks_grey", { m: 0.85, gain: 1.6, tint: "#a58a6f", relief: 1.4, own: true });
  k.box(w, 0.07, d, kayuTop, [0, 0.745, 0], { parent: g, r: 0.012 });
  k.box(w - 0.14, 0.34, 0.04, kayuKaki, [0, 0.54, d / 2 - 0.08], { parent: g });
  for (const sx of [-1, 1]) {
    for (const sz of [-1, 1]) {
      k.box(0.08, 0.72, 0.08, kayuKaki, [sx * (w / 2 - 0.1), 0.36, sz * (d / 2 - 0.08)], { parent: g });
    }
  }
  k.box(w - 0.16, 0.04, d - 0.18, kayuKaki, [0, 0.22, 0], { parent: g });
  return g;
}

function buatTenda(k: Kit, p: V3, w: number, d: number, warna1: string, warna2: string, h = 2.68, seed = 1) {
  const g = new THREE.Group();
  g.position.set(...p);
  k.group.add(g);
  const tiangMat = foto("wood_planks_grey", { m: 0.75, gain: 1.55, tint: "#8d7254", relief: 1.5, own: true });
  for (const sx of [-1, 1]) {
    batang(k, [sx * (w / 2), 0, d / 2], [sx * (w / 2), h - 0.12, d / 2], 0.042, tiangMat, g);
    batang(k, [sx * (w / 2), 0, -d / 2], [sx * (w / 2), h + 0.18, -d / 2], 0.046, tiangMat, g);
    batang(k, [sx * (w / 2), h + 0.18, -d / 2], [sx * (w / 2), h - 0.14, d / 2 + 0.28], 0.036, tiangMat, g);
  }
  batang(k, [-w / 2 - 0.12, h - 0.1, d / 2 + 0.15], [w / 2 + 0.12, h - 0.1, d / 2 + 0.15], 0.034, tiangMat, g);
  batang(k, [-w / 2 - 0.12, h + 0.18, -d / 2], [w / 2 + 0.12, h + 0.18, -d / 2], 0.036, tiangMat, g);
  const atapMat = cloth(kain(warna1, warna2, 8, false), false);
  const atap = k.mesh(new THREE.PlaneGeometry(w + 0.45, d + 0.72, 10, 4), atapMat, [0, h + 0.05, 0.08], { parent: g });
  atap.rotation.x = -Math.PI / 2 + 0.19;
  const rumbai = k.mesh(new THREE.PlaneGeometry(w + 0.45, 0.26, 12, 1), atapMat, [0, h - 0.24, d / 2 + 0.39], { parent: g });
  rumbai.rotation.x = 0.05;
  k.anim.push((T) => {
    rumbai.rotation.x = 0.05 + Math.sin(T * 2.1 + seed) * 0.06;
  });
  return g;
}

function buatKeranjang(k: Kit, p: V3, isiWarna: string, jumlah: number, seed: number, r = 0.24, h = 0.2) {
  const g = new THREE.Group();
  g.position.set(...p);
  k.group.add(g);
  const anyam = foto("wood_planks_dirt", { m: 0.42, gain: 1.9, tint: "#d8ad74", relief: 1.8, own: true });
  (anyam as THREE.MeshStandardMaterial).side = THREE.DoubleSide;
  k.mesh(new THREE.CylinderGeometry(r, r * 0.78, h, 20, 1, true), anyam, [0, h / 2, 0], { parent: g });
  k.mesh(new THREE.CircleGeometry(r * 0.78, 18), anyam, [0, 0.015, 0], { parent: g, rx: -Math.PI / 2 });
  k.mesh(new THREE.TorusGeometry(r, 0.018, 8, 22), anyam, [0, h, 0], { parent: g, rx: Math.PI / 2 });
  const q = rng(seed);
  const items: T1[] = [];
  for (let i = 0; i < jumlah; i++) {
    const a = q() * Math.PI * 2;
    const rr = Math.sqrt(q()) * (r - 0.055);
    items.push({
      p: [Math.cos(a) * rr, h * 0.55 + q() * 0.095, Math.sin(a) * rr],
      r: [q() * 6, q() * 6, q() * 6],
      s: 0.75 + q() * 0.45,
    });
  }
  const geom = new THREE.CapsuleGeometry(0.018, 0.068, 4, 8);
  tabur(k, geom, new THREE.MeshStandardMaterial({ color: isiWarna, roughness: 0.34 }), items, true, g);
  return g;
}

function buatBaskomCabai(k: Kit, p: V3) {
  const g = new THREE.Group();
  g.name = "baskomCabai";
  g.position.set(p[0], 0.78, p[2]);
  k.group.add(g);
  const enamelLuar = new THREE.MeshStandardMaterial({ color: "#2c6ca8", metalness: 0.25, roughness: 0.32, side: THREE.DoubleSide });
  const enamelBibir = new THREE.MeshStandardMaterial({ color: "#f4f7fb", roughness: 0.28 });
  k.mesh(new THREE.CylinderGeometry(0.3, 0.21, 0.2, 28, 1, true), enamelLuar, [0, 0.1, 0], { parent: g });
  k.mesh(new THREE.CircleGeometry(0.21, 24), enamelLuar, [0, 0.01, 0], { parent: g, rx: -Math.PI / 2 });
  k.mesh(new THREE.TorusGeometry(0.3, 0.022, 10, 28), enamelBibir, [0, 0.2, 0], { parent: g, rx: Math.PI / 2 });

  const sambalMat = new THREE.MeshStandardMaterial({
    color: "#c82618",
    roughness: 0.22,
    metalness: 0.05,
    emissive: "#5e0b04",
    emissiveIntensity: 0.32,
  });
  k.mesh(new THREE.CircleGeometry(0.278, 28), sambalMat, [0, 0.155, 0], { parent: g, rx: -Math.PI / 2 });

  const q = rng(77);
  const cabaiList: T1[] = [];
  for (let i = 0; i < 34; i++) {
    const a = q() * Math.PI * 2;
    const rr = Math.sqrt(q()) * 0.235;
    cabaiList.push({
      p: [Math.cos(a) * rr, 0.165 + q() * 0.015, Math.sin(a) * rr],
      r: [Math.PI / 2 + (q() - 0.5) * 0.5, q() * 6, (q() - 0.5) * 0.4],
      s: 0.72 + q() * 0.55,
    });
  }
  tabur(k, new THREE.CapsuleGeometry(0.014, 0.056, 4, 8), new THREE.MeshStandardMaterial({ color: "#ff3a1e", roughness: 0.28, emissive: "#4a0b04", emissiveIntensity: 0.28 }), cabaiList, true, g);

  const cabaiHijau: T1[] = [];
  for (let i = 0; i < 12; i++) {
    const a = q() * Math.PI * 2;
    const rr = Math.sqrt(q()) * 0.22;
    cabaiHijau.push({
      p: [Math.cos(a) * rr, 0.166, Math.sin(a) * rr],
      r: [Math.PI / 2 + (q() - 0.5) * 0.35, q() * 6, 0],
      s: 0.68 + q() * 0.35,
    });
  }
  tabur(k, new THREE.CapsuleGeometry(0.012, 0.044, 4, 8), new THREE.MeshStandardMaterial({ color: "#4f9c35", roughness: 0.36 }), cabaiHijau, true, g);

  const koinList: T1[] = [];
  for (let i = 0; i < 20; i++) {
    const a = q() * Math.PI * 2;
    const rr = Math.sqrt(q()) * 0.205;
    koinList.push({
      p: [Math.cos(a) * rr, 0.164 + (i % 3) * 0.008, Math.sin(a) * rr],
      r: [(q() - 0.5) * 0.55, q() * 6, (q() - 0.5) * 0.55],
      s: 0.92 + q() * 0.25,
    });
  }
  tabur(k, new THREE.CylinderGeometry(0.036, 0.036, 0.009, 16), koinMat(), koinList, true, g);

  const ulekanMat = foto("mossy_rock", { m: 0.55, gain: 1.55, sat: 0.15, relief: 1.6, own: true });
  const ulekan = new THREE.Group();
  ulekan.position.set(0.14, 0.21, -0.09);
  ulekan.rotation.set(0.35, -0.45, -0.95);
  k.cyl(0.032, 0.048, 0.21, ulekanMat, [0, 0, 0], { parent: ulekan });
  k.ball(0.052, ulekanMat, [0, -0.1, 0], { parent: ulekan });
  k.ball(0.036, ulekanMat, [0, 0.1, 0], { parent: ulekan });
  g.add(ulekan);
  return g;
}

function buatTumpukanKoin(k: Kit, p: V3) {
  const g = new THREE.Group();
  g.name = "koinTumpuk";
  g.position.set(p[0], 0.78, p[2]);
  k.group.add(g);
  const emas = koinMat();
  const perak = koinPerakMat();
  const stacks: [number, number, number, boolean][] = [
    [-0.1, 0.02, 7, true],
    [-0.01, -0.05, 10, true],
    [0.08, 0.03, 6, true],
    [0.02, 0.08, 5, false],
    [-0.14, -0.06, 4, false],
    [0.14, -0.04, 8, true],
  ];
  for (const [sx, sz, count, isGold] of stacks) {
    for (let i = 0; i < count; i++) {
      const c = k.cyl(0.034, 0.034, 0.01, isGold ? emas : perak, [sx + (i % 2) * 0.002, 0.006 + i * 0.011, sz], { parent: g, seg: 18 });
      c.rotation.y = i * 0.5;
    }
  }
  const tetesMat = new THREE.MeshStandardMaterial({
    color: "#ff3a1a",
    roughness: 0.14,
    emissive: "#a01808",
    emissiveIntensity: 0.45,
    transparent: true,
    opacity: 0.88,
  });
  const q = rng(19);
  for (let i = 0; i < 8; i++) {
    k.ball(0.011 + q() * 0.007, tetesMat, [(q() - 0.5) * 0.24, 0.075 + q() * 0.04, (q() - 0.5) * 0.16], { parent: g, squash: 0.55 });
  }
  return g;
}

function buatPetiKayu(k: Kit, p: V3) {
  const g = new THREE.Group();
  g.name = "petiKayu";
  g.position.set(...p);
  k.group.add(g);
  const kayu = foto("wood_planks_grey", { m: 0.8, gain: 1.85, tint: "#cfa672", relief: 1.6, own: true });
  k.box(0.56, 0.44, 0.42, kayu, [0, 0, 0], { parent: g, r: 0.015 });
  const gelap = new THREE.MeshStandardMaterial({ color: "#5f4630", roughness: 0.85 });
  for (const y of [-0.14, 0, 0.14]) {
    k.box(0.58, 0.028, 0.44, gelap, [0, y, 0], { parent: g });
  }
  const tomat = new THREE.MeshStandardMaterial({ color: "#e3422b", roughness: 0.35 });
  for (let i = 0; i < 6; i++) {
    k.ball(0.048, tomat, [-0.14 + (i % 3) * 0.13, 0.24, -0.07 + Math.floor(i / 3) * 0.13], { parent: g, squash: 0.82 });
  }
  return g;
}

function buatEmberIkan(k: Kit, p: V3, tumpah: boolean) {
  const g = new THREE.Group();
  g.name = "emberIkan";
  g.position.set(p[0], 0.24, p[2]);
  if (tumpah) {
    g.position.set(p[0] + 0.18, 0.23, p[2] + 0.08);
    g.rotation.z = -1.42;
    g.rotation.x = 0.25;
  }
  k.group.add(g);
  const emberMat = new THREE.MeshStandardMaterial({ color: "#2c88bf", roughness: 0.36, metalness: 0.08, side: THREE.DoubleSide });
  const rimMat = new THREE.MeshStandardMaterial({ color: "#d8ecf8", roughness: 0.3 });
  k.mesh(new THREE.CylinderGeometry(0.27, 0.2, 0.48, 26, 1, true), emberMat, [0, 0, 0], { parent: g });
  k.mesh(new THREE.CircleGeometry(0.2, 22), emberMat, [0, -0.23, 0], { parent: g, rx: -Math.PI / 2 });
  k.mesh(new THREE.TorusGeometry(0.27, 0.02, 8, 24), rimMat, [0, 0.24, 0], { parent: g, rx: Math.PI / 2 });
  if (!tumpah) {
    const air = new THREE.MeshStandardMaterial({ color: "#69bddb", roughness: 0.12, metalness: 0.25, transparent: true, opacity: 0.85 });
    k.mesh(new THREE.CircleGeometry(0.25, 22), air, [0, 0.16, 0], { parent: g, rx: -Math.PI / 2 });
    const ikanMat = new THREE.MeshStandardMaterial({ color: "#c6d6e2", metalness: 0.55, roughness: 0.28 });
    for (let i = 0; i < 4; i++) {
      const a = i * 1.55;
      const f = k.ball(0.052, ikanMat, [Math.cos(a) * 0.11, 0.2, Math.sin(a) * 0.09], { parent: g, squash: 0.52 });
      f.scale.x = 1.9;
      f.rotation.y = a;
      f.rotation.z = 0.5;
    }
  }
  return g;
}

function buatKoinHambur(k: Kit, center: V3, aktif: boolean) {
  const g = new THREE.Group();
  g.name = "koinHambur";
  g.visible = aktif;
  k.group.add(g);
  const q = rng(303);
  const emas = koinMat();
  const perak = koinPerakMat();
  for (let i = 0; i < 28; i++) {
    const a = q() * Math.PI * 2;
    const rr = 0.18 + q() * 1.05;
    const c = k.cyl(0.036, 0.036, 0.01, i % 4 === 0 ? perak : emas, [center[0] + Math.cos(a) * rr - 0.35, 0.012, center[2] + Math.sin(a) * rr * 0.72], { parent: g, seg: 14 });
    c.userData = { ax: Math.cos(a), az: Math.sin(a), rr, phase: q() * 6, spin: 4 + q() * 8 };
  }
  return g;
}

function buatIkanTumpah(k: Kit, center: V3) {
  const g = new THREE.Group();
  g.name = "ikanTumpah";
  k.group.add(g);
  const ikanMat = new THREE.MeshStandardMaterial({ color: "#d2dfe8", metalness: 0.62, roughness: 0.24 });
  const siripMat = new THREE.MeshStandardMaterial({ color: "#6f8a9c", roughness: 0.5 });
  const spots: [number, number, number][] = [
    [center[0] - 0.18, 0.22, 0.4],
    [center[0] + 0.08, 0.42, -0.6],
    [center[0] - 0.36, -0.1, 1.1],
    [center[0] + 0.34, 0.15, 2.2],
    [center[0] - 0.05, 0.05, -1.3],
  ];
  for (const [fx, fz, ry] of spots) {
    const f = new THREE.Group();
    f.position.set(fx, 0.035, center[2] + fz);
    f.rotation.y = ry;
    const body = k.ball(0.058, ikanMat, [0, 0, 0], { parent: f, squash: 0.55 });
    body.scale.x = 2.05;
    k.box(0.07, 0.01, 0.08, siripMat, [-0.14, 0, 0], { parent: f, ry: 0.2 });
    k.ball(0.012, "#182028", [0.082, 0.015, 0.024], { parent: f });
    k.ball(0.012, "#182028", [0.082, 0.015, -0.024], { parent: f });
    g.add(f);
  }
  return g;
}

function buatKiosBelakang(k: Kit, p: V3, warnaDinding: string, warnaAtap: string, ry: number, seed: number) {
  const g = new THREE.Group();
  g.position.set(...p);
  g.rotation.y = ry;
  k.group.add(g);
  const o = { parent: g };
  const dinding = foto("painted_plaster_wall", { m: 1.9, gain: 1.45, tint: warnaDinding, relief: 1.4, damp: 0.35, own: true });
  const seng = foto("corrugated_iron", { m: 1.25, gain: 1.5, tint: warnaAtap, relief: 1.6, moss: 0.32, mossFoto: "rust_coarse_01", mossTint: "#b66838", own: true });
  k.box(2.9, 2.55, 2.1, dinding, [0, 1.275, 0], { ...o, r: 0.02 });
  solid(k, [[-1.65, 0], [1.65, 0], [0, 0.85]], 2.5, seng as any, [0, 2.52, 0.05], o as any);
  k.box(1.9, 1.2, 0.08, new THREE.MeshStandardMaterial({ color: "#2f241f", roughness: 0.9 }), [0, 1.25, 1.03], o);
  const awning = k.mesh(new THREE.PlaneGeometry(2.8, 0.95), cloth(kain(warnaAtap, "#fff4df", 6, false), false), [0, 2.02, 1.38], o);
  awning.rotation.x = -Math.PI / 2 + 0.36;
  k.box(0.55, 0.32, 0.05, tulis(512, 180, "#fff2d6", (x) => {
    x.fillStyle = seed % 2 === 0 ? "#b82e24" : "#1e529a";
    x.font = `900 108px ${font}`;
    x.fillText(seed % 2 === 0 ? "SAYUR" : "SEMBAKO", 256, 98, 460);
  }, false, 0.14), [0, 2.36, 1.08], { ...o, r: 0 });
  return g;
}

function buildPasar(k: Kit, mode: ModePasar) {
  const q = rng(14);
  const dome = langit(k, {
    top: "#5e8fd2",
    mid: "#f0bd95",
    horizon: "#ffe1ad",
    sun: [0.46, 0.2, -0.86],
    sunColor: "#fff2c6",
    cloud: "#c7a4ab",
    cloudLit: "#ffe0b8",
    cover: 0.48,
    seed: 9,
  });

  k.mesh(
    new THREE.PlaneGeometry(68, 60),
    foto("cobblestone_floor_08", { m: 1.75, gain: 1.38, sat: 0.92, tint: "#e6d8c4", relief: 1.85, wet: 0.42 }),
    [0, 0, -14],
    { rx: -Math.PI / 2, cast: false }
  );
  genangan(k, { area: [-5.5, 5.5, -5.5, 3.8], cover: 0.56, y: 0.005, tint: "#d8cbb8", seed: 11, ripple: 0.72 });

  buatMeja(k, [0, 0, -1.25], 2.36, 0.85, "#d49b68");
  buatTenda(k, [0, 0, -1.52], 2.86, 1.86, "#d43f30", "#fff1d6", 2.74, 2);
  k.box(
    2.18,
    0.46,
    0.06,
    tulis(1024, 220, "#fff1cf", (x) => {
      x.fillStyle = "#c82c20";
      x.font = `900 116px ${font}`;
      x.fillText("CABAI BU SARI", 512, 122, 930);
    }, false, 0.16),
    [0, 2.32, -0.62],
    { r: 0 }
  );

  const B: Bo[] = Array.from({ length: 12 }, (_, i) => ({
    p: [-1.0 + i * 0.18, 2.04, -0.62] as V3,
    c: "#ffd580",
    f: i / 8,
  }));
  bohlam(k, k.group, B, true, 0.028, 3);
  k.point("#ffcf88", 6.5, [0, 1.85, 0.5], { dist: 6.5 });

  buatBaskomCabai(k, BASKOM);
  if (mode === "pagi") {
    buatTumpukanKoin(k, KOIN_MEJA);
  }

  buatKeranjang(k, [-0.94, 0.78, -1.28], "#e62f1e", 28, 31, 0.21, 0.17);
  buatKeranjang(k, [0.92, 0.78, -1.32], "#ff761e", 26, 32, 0.2, 0.16);
  buatKeranjang(k, [0.05, 0.78, -1.42], "#9e2f68", 22, 33, 0.19, 0.15);
  buatKeranjang(k, [-1.05, 0, -0.62], "#d62828", 34, 41, 0.25, 0.2);
  buatKeranjang(k, [1.05, 0, -0.62], "#489632", 26, 42, 0.24, 0.19);

  buatMeja(k, [-2.78, 0, -1.35], 1.72, 0.78, "#be9b72");
  buatTenda(k, [-2.78, 0, -1.56], 2.05, 1.62, "#246bb5", "#f0f7ff", 2.66, 5);
  buatKeranjang(k, [-2.42, 0.78, -1.24], "#47a038", 24, 51, 0.22, 0.18);
  buatKeranjang(k, [-3.06, 0.78, -1.28], "#f08a24", 26, 52, 0.22, 0.18);

  buatMeja(k, [2.78, 0, -1.28], 1.72, 0.78, "#a6b5bc");
  buatTenda(k, [2.78, 0, -1.48], 2.05, 1.65, "#1c8f83", "#e8faf8", 2.68, 7);
  k.box(
    1.36,
    0.34,
    0.05,
    tulis(768, 180, "#e8f7ff", (x) => {
      x.fillStyle = "#165f8e";
      x.font = `900 104px ${font}`;
      x.fillText("IKAN SEGAR", 384, 102, 700);
    }, false, 0.14),
    [2.78, 2.24, -0.65],
    { r: 0 }
  );

  buatPetiKayu(k, PETI_POS);
  buatEmberIkan(k, EMBER_POS, mode === "rusuh");
  buatKoinHambur(k, EMBER_POS, mode === "rusuh");
  if (mode === "rusuh") {
    buatIkanTumpah(k, EMBER_POS);
    genangan(k, { area: [0.85, 2.45, -0.45, 1.15], cover: 1.0, y: 0.008, tint: "#9ed8ef", seed: 88, ripple: 1.1 });
  }

  buatKiosBelakang(k, [-4.3, 0, -5.8], "#e8b892", "#c84c36", 0.22, 1);
  buatKiosBelakang(k, [-1.1, 0, -6.9], "#9ec4d6", "#2d6ea8", 0.04, 2);
  buatKiosBelakang(k, [2.2, 0, -6.5], "#d4c490", "#2d8e6c", -0.14, 3);
  buatKiosBelakang(k, [5.1, 0, -5.4], "#d89a86", "#b85432", -0.28, 4);

  lampuHias(k, [-2.78, 2.65, -0.75], [0, 2.75, -0.68], { n: 10, sag: 0.26, glow: 0.35 });
  lampuHias(k, [0, 2.75, -0.68], [2.78, 2.68, -0.68], { n: 10, sag: 0.26, glow: 0.35 });
  rope(k, [-4.5, 3.1, -4.5], [4.8, 3.2, -4.3], { r: 0.015, color: "#2f2a28", sag: 0.35 });
  for (const [x, z, s] of [[-5.6, -4.2, 1.15], [6.1, -4.8, 1.2], [-2.8, -11.5, 1.35], [3.6, -11.2, 1.3]]) {
    kelapa(k, [x, 0, z], s, { seed: Math.round(x * 5) });
  }
  ridge(k, -28, { kind: "town", color: "#8d8fa8", h: 7.5, w: 96 } as any);
  padi(k, { area: [-5.8, -4.0, -4.2, 0.8], n: 180, kind: "rumput", color: "#5b7c3a", glow: 0.32, seed: 12, y: 0, h: 0.42 } as any);
  padi(k, { area: [4.2, 6.2, -4.2, 0.8], n: 180, kind: "rumput", color: "#5b7c3a", glow: 0.32, seed: 15, y: 0, h: 0.42 } as any);

  const daunList: T1[] = Array.from({ length: 34 }, () => ({
    p: [(q() - 0.5) * 7.2, 0.012, -3.2 + q() * 5.2] as V3,
    r: [0, q() * 6, 0] as V3,
    s: 0.65 + q() * 0.7,
  }));
  tabur(k, new THREE.CapsuleGeometry(0.014, 0.052, 4, 8), new THREE.MeshStandardMaterial({ color: "#d83422", roughness: 0.4 }), daunList, false);
  tabur(k, gumpal(0.06, 9, 0.4, 2), foto("mossy_rock", { m: 0.8, gain: 1.4, relief: 1.5, own: true }), Array.from({ length: 16 }, () => ({
    p: [(q() < 0.5 ? -1 : 1) * (2.8 + q() * 1.8), 0.03, -2.5 + q() * 4.0] as V3,
    r: [q() * 6, q() * 6, 0] as V3,
    s: 0.7 + q() * 0.9,
  })));

  k.particles("dust", { at: [0, 1.5, -0.8], spread: [7, 2.8, 6], n: 75 });
  k.contact(0, -1.25, 2.5, 1.0);
  k.contact(EMBER_POS[0], EMBER_POS[2], 0.8, 0.8);
  k.contact(PETI_POS[0], PETI_POS[2], 0.75, 0.6);
  langitPadat(k, dome as any);
}

export const setPasarPagi = (k: Kit) => buildPasar(k, "pagi");
export const setPasarKosong = (k: Kit) => buildPasar(k, "kosong");
export const setPasarRusuh = (k: Kit) => buildPasar(k, "rusuh");

export const setPasarMikro = (k: Kit) => {
  const dome = langit(k, {
    top: "#4a2818",
    mid: "#8c3e1a",
    horizon: "#e08e45",
    sun: [0.35, 0.4, -0.8],
    sunColor: "#ffe8b0",
    cloud: "#5c2814",
    cloudLit: "#ff9b42",
    cover: 0.4,
    seed: 21,
  });
  const papanKayu = foto("wood_planks_dirt", { m: 1.0, gain: 1.65, tint: "#9b633c", relief: 1.6, own: true });
  k.mesh(new THREE.PlaneGeometry(18, 12), papanKayu, [0, 0.68, -2.0], { rx: -Math.PI / 2, cast: false });
  k.box(8, 5, 0.2, foto("red_brick_03", { m: 1.4, gain: 1.05, tint: "#8f5b46", relief: 1.5, own: true }), [0, 2.2, -3.4]);

  const koin = new THREE.Group();
  koin.position.set(...MIKRO_KOIN);
  koin.rotation.set(0.32, 0.22, -0.08);
  k.group.add(koin);

  const emas = koinMat();
  k.cyl(0.56, 0.56, 0.1, emas, [0, 0, 0], { parent: koin, rx: Math.PI / 2, seg: 48 });
  k.mesh(new THREE.TorusGeometry(0.51, 0.032, 12, 48), emas, [0, 0, 0.048], { parent: koin });
  k.cyl(0.24, 0.24, 0.03, new THREE.MeshStandardMaterial({ color: "#d89b18", metalness: 0.85, roughness: 0.3 }), [0, 0, 0.046], { parent: koin, rx: Math.PI / 2, seg: 28 });

  const minyakMat = new THREE.MeshStandardMaterial({
    color: "#ff3b14",
    roughness: 0.08,
    metalness: 0.12,
    emissive: "#d42c08",
    emissiveIntensity: 0.62,
    transparent: true,
    opacity: 0.86,
  });
  const drops: [number, number, number, number][] = [
    [-0.18, 0.2, 0.085, 0.11],
    [0.14, 0.16, 0.082, 0.09],
    [-0.02, -0.05, 0.088, 0.14],
    [0.24, -0.14, 0.082, 0.08],
    [-0.28, -0.1, 0.08, 0.095],
    [0.06, -0.28, 0.082, 0.075],
    [-0.14, -0.32, 0.078, 0.07],
    [0.08, 0.34, 0.075, 0.065],
  ];
  for (const [dx, dy, dz, r] of drops) {
    const d = k.ball(r, minyakMat, [dx, dy, dz], { parent: koin, squash: 0.65 });
    d.scale.y = 1.28;
    k.ball(r * 0.28, new THREE.MeshBasicMaterial({ color: HDR("#ffe9c8", 3.2) }), [dx - r * 0.25, dy + r * 0.28, dz + r * 0.52], { parent: koin, cast: false });
  }
  const cabe = new THREE.MeshStandardMaterial({ color: "#e32414", roughness: 0.25, emissive: "#540804", emissiveIntensity: 0.4 });
  const c1 = k.mesh(new THREE.CapsuleGeometry(0.085, 0.48, 6, 12), cabe, [-0.62, 0.88, -0.25]);
  c1.rotation.set(0.15, 0.4, 1.2);
  const c2 = k.mesh(new THREE.CapsuleGeometry(0.075, 0.42, 6, 12), cabe, [0.58, 0.86, -0.28]);
  c2.rotation.set(-0.1, -0.5, -1.15);

  k.anim.push((T) => {
    koin.rotation.y = 0.22 + Math.sin(T * 1.4) * 0.14;
    koin.position.y = MIKRO_KOIN[1] + Math.sin(T * 1.8) * 0.025;
  });
  k.point("#ffd08a", 9, [0.85, 2.1, 0.85], { dist: 6 });
  k.point("#ff5226", 6, [-0.8, 1.1, 0.45], { dist: 4.5 });
  k.particles("dust", { at: [0, 1.45, -0.35], spread: [2.8, 1.8, 2.2], n: 45 });
  langitPadat(k, dome as any);
};
