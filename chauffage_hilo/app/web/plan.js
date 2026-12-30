"use strict";
/* Plan facultatif : la personne place ses pièces au doigt, puis les voit à plat ou en 3D. Sans plan, la page reste en cartes. */
const NS = "http://www.w3.org/2000/svg";
const svg = (nom, attrs = {}, texte) => { const e = document.createElementNS(NS, nom); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); if (texte != null) e.textContent = texte; return e; };
const coins = p => p.points || [[p.x, p.y], [p.x + p.l, p.y], [p.x + p.l, p.y + p.h], [p.x, p.y + p.h]];
const boite = p => ({x: p.x, y: p.y, X: p.x + p.l, Y: p.y + p.h});
const centre = p => ({x: p.x + p.l / 2, y: p.y + p.h / 2, l: p.l, h: p.h});
/* bleu (15° et moins) à orange (25° et plus) ; la température est toujours écrite */
const ECHELLE = [[15, [150, 190, 232]], [18, [203, 222, 232]], [20, [236, 235, 220]], [22, [248, 214, 168]], [25, [240, 160, 110]]];
function couleur(t) {
  if (t == null) return "var(--vide)";
  if (t <= 15) return `rgb(${ECHELLE[0][1]})`;
  for (let i = 1; i < ECHELLE.length; i++) { const [a, ca] = ECHELLE[i - 1], [b, cb] = ECHELLE[i]; if (t <= b) return `rgb(${ca.map((x, k) => Math.round(x + (cb[k] - x) * (t - a) / (b - a)))})`; }
  return `rgb(${ECHELLE.at(-1)[1]})`;
}

const Plan = (() => {
  let forme = "cartes", choisie = null, ed = null, glisse = false, cadreFige = "";
  try { forme = localStorage.getItem("forme") || "cartes"; } catch { /* stockage refusé */ }
  const existe = () => !!conf?.plan?.length;
  const cle = p => p.piece || "~" + p.nom;
  /* les pièces du plan, avec leurs mesures du moment */
  const garnies = l => l.map(p => { const e = p.piece && etat.pieces.find(x => x.id === p.piece); return {...p, id: cle(p), nom: e ? e.nom : p.nom, temp: e?.disponible ? e.temperature : null, mesure: !!e, activite: e?.chauffe ? "chauffe" : "", vise: e?.voulue ?? e?.consigne}; });
  const changer = f => { forme = f; try { localStorage.setItem("forme", f); } catch { /* idem */ } dessiner(true); };
  const toucher = id => { choisie = id; dessiner(true); };

  /* ---------- dans la page Maison : cartes, plan ou 3D */
  function pieces() {
    if (ed) return editeur();
    if (!existe()) return [el("div.pieces", {style: "margin-top:16px"}, etat.pieces.map(p => carte(p))), el("p", {style: "margin-top:14px"}, el("button.lien", {onclick: commencer}, "Voir tes pièces sur un plan, ou en 3D"), el("span.doux.petit", null, " (facultatif)"))];
    const vues = el("div.vues", {role: "group", "aria-label": "Affichage"}, [["cartes", "Cartes"], ["plan", "Plan"], ["3d", "3D"]].map(([f, t]) => el("button", {"aria-pressed": String(forme === f), onclick: () => changer(f)}, t)));
    if (forme === "cartes") return [vues, el("div.pieces", null, etat.pieces.map(p => carte(p)))];
    const l = garnies(conf.plan), avec = l.filter(p => p.mesure);
    if (!avec.some(p => p.id === choisie)) choisie = avec[0]?.id;
    const i = avec.findIndex(p => p.id === choisie), aller = s => toucher(avec[(i + s + avec.length) % avec.length].id), p = etat.pieces.find(x => x.id === choisie), hors = etat.pieces.filter(x => !avec.some(q => q.id === x.id));
    return [vues, el(forme === "3d" ? "div.cadre.en3d" : "div.cadre", null, svg("svg", {id: "plan", role: "group"})),
      p && el("div.une", null, carte(p, avec.length > 1 && el("div.rang", null, el("button.rond", {"aria-label": "Pièce précédente", onclick: () => aller(-1)}, "‹"), el("button.rond", {"aria-label": "Pièce suivante", onclick: () => aller(1)}, "›")))),
      hors.length ? [el("p.doux.petit", null, "Pas encore sur le plan :"), el("div.pieces", null, hors.map(x => carte(x)))] : null,
      el("p", null, el("button.lien", {onclick: commencer}, "Modifier le plan"))];
  }
  /* le dessin a besoin de la taille à l'écran : après la mise en place */
  function apres() {
    const s = $("#plan"); if (!s) return;
    if (!ed && forme === "3d") Vue3D.dessiner(s, garnies(conf.plan), choisie, id => garnies(conf.plan).find(p => p.id === id)?.mesure && toucher(id));
    else plat(s, garnies(ed || conf.plan));
  }
  function plat(s, l) {
    const bs = l.map(boite), x = Math.min(...bs.map(b => b.x)), y = Math.min(...bs.map(b => b.y)), X = Math.max(...bs.map(b => b.X)), Y = Math.max(...bs.map(b => b.Y)), m = ed ? 4 : .5;
    if (!glisse) cadreFige = `${x - m} ${y - m} ${X - x + 2 * m} ${Y - y + 2 * m}`;
    s.setAttribute("viewBox", cadreFige); s.replaceChildren(); s.style.touchAction = ed ? "none" : "";   // au doigt, glisser une pièce ne fait pas défiler la page
    const k = Math.max(X - x, Y - y) / 100;
    for (const p of [...l].sort((a, b) => (a.id === choisie) - (b.id === choisie))) {
      const g = svg("g", {class: "p" + (p.id === choisie ? " sel" : "") + (ed ? " ed" : "")}), lt = Math.min(p.l / (Math.max(p.nom.length, 6) * .56), p.h * .2, 4 * k), gros = Math.min(p.l / 3.4, p.h * .34, 8 * k), nu = ed || !p.mesure;
      g.append(svg("rect", {class: "f", x: p.x, y: p.y, width: p.l, height: p.h, "stroke-width": (p.id === choisie ? 1.5 : .8) * k, style: `fill:${couleur(ed ? null : p.temp)}`}));
      g.append(svg("text", {x: p.x + p.l / 2, y: p.y + p.h / 2 + (nu ? lt * .35 : -gros * .4), "font-size": lt, class: nu && !ed ? "doux" : ""}, p.nom));
      if (!nu) { g.append(svg("text", {x: p.x + p.l / 2, y: p.y + p.h / 2 + gros * .62, "font-size": gros, class: "t"}, deg(p.temp))); if (p.activite) g.append(svg("text", {x: p.x + p.l / 2, y: p.y + p.h / 2 + gros * .62 + lt * 1.35, "font-size": lt * .9, class: "c"}, `chauffe → ${deg(p.vise)}`)); }
      if (ed) g.onpointerdown = ev => tirer(ev, p.id, false);
      else if (p.mesure) { g.onclick = () => toucher(p.id); g.setAttribute("tabindex", "0"); g.setAttribute("role", "button"); g.setAttribute("aria-label", `${p.nom}, ${deg(p.temp)}`); g.onkeydown = ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); toucher(p.id); } }; }
      s.append(g);
      if (ed && p.id === choisie) { const c = svg("circle", {class: "poignee", cx: p.x + p.l, cy: p.y + p.h, r: 3.2 * k, "stroke-width": .8 * k}); c.onpointerdown = ev => tirer(ev, p.id, true); s.append(c); }
    }
  }

  /* ---------- placer ses pièces */
  function commencer() {
    ed = copie(conf.plan || []);
    let n = ed.length ? Math.max(...ed.map(p => p.y + p.h)) + 2 : 0, i = 0;
    for (const p of etat.pieces) if (!ed.some(q => q.piece === p.id)) { ed.push({piece: p.id, x: i % 2 * 14, y: n + Math.floor(i / 2) * 11, l: 14, h: 11}); i++; }
    choisie = null; dessiner(true); scrollTo(0, 0);
  }
  function tirer(ev, id, taille) {
    ev.preventDefault();
    const s = $("#plan"), p = ed.find(q => cle(q) === id), o = {...p}, autres = ed.filter(q => q !== p), pt = e => new DOMPoint(e.clientX, e.clientY).matrixTransform(s.getScreenCTM().inverse()), d = pt(ev);
    choisie = id; glisse = true;
    /* aimant : un côté près de celui d'une autre pièce s'y colle, pour ne pas laisser de fente */
    const aimant = (v, bords) => { const b = bords.map(x => [Math.abs(x - v), x]).sort((a, c) => a[0] - c[0])[0]; return b && b[0] < 1.3 ? b[1] : Math.round(v); };
    const bx = autres.flatMap(q => [q.x, q.x + q.l]), by = autres.flatMap(q => [q.y, q.y + q.h]);
    const cale = (v, t, bords) => { const a = aimant(v, bords), b = aimant(v + t, bords) - t; return Math.abs(b - v) < Math.abs(a - v) && bords.includes(b + t) ? b : a; };
    const bouge = e => { const q = pt(e), dx = q.x - d.x, dy = q.y - d.y;
      if (taille) { p.l = Math.max(3, aimant(o.x + o.l + dx, bx) - p.x); p.h = Math.max(3, aimant(o.y + o.h + dy, by) - p.y); } else { p.x = cale(o.x + dx, p.l, bx); p.y = cale(o.y + dy, p.h, by); }
      apres(); };
    const fin = () => { removeEventListener("pointermove", bouge); removeEventListener("pointerup", fin); removeEventListener("pointercancel", fin); glisse = false; dessiner(true); };
    addEventListener("pointermove", bouge); addEventListener("pointerup", fin); addEventListener("pointercancel", fin); apres();
  }
  const dessus = () => { for (const [i, a] of ed.entries()) for (const b of ed.slice(i + 1)) if (Math.min(a.x + a.l, b.x + b.l) - Math.max(a.x, b.x) > .5 && Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y) > .5)
    return garnies([a, b]).map(p => `« ${p.nom} »`).join(" et "); return ""; };
  function editeur() {
    const p = ed.find(q => cle(q) === choisie), nom = p && (etat.pieces.find(x => x.id === p.piece)?.nom || p.nom);
    const ajouter = () => { const n = prompt("Nom de la pièce (salle de bain, couloir…)")?.trim(); if (!n) return; if (ed.some(q => cle(q) === "~" + n)) return dire("Ce nom est déjà sur le plan."); ed.push({piece: null, nom: n.slice(0, 40), x: Math.max(0, ...ed.map(q => q.x + q.l)), y: 0, l: 8, h: 8}); choisie = "~" + n.slice(0, 40); dessiner(true); };
    return [el("h2", {style: "margin-top:16px"}, "Place tes pièces"), el("p.doux.petit", null, "Glisse une pièce pour la déplacer, le rond dans son coin pour l'agrandir. Les côtés se collent tout seuls. Pas besoin d'être précis."),
      el("div.cadre", null, svg("svg", {id: "plan", role: "group", "aria-label": "Plan à modifier"})),
      dessus() && el("p.avis.alerte", {style: "margin-top:12px"}, `${dessus()} se chevauchent : écarte-les un peu, sinon la 3D sera brouillée.`),
      el("div.rang", {style: "margin-top:12px"}, el("button", {onclick: ajouter}, "Ajouter une pièce sans thermostat"), p && !p.piece && el("button", {onclick: () => { ed = ed.filter(q => q !== p); choisie = null; dessiner(true); }}, `Retirer « ${nom} »`)),
      el("div.rang", {style: "margin-top:12px"}, el("button.plein", {onclick: async () => { const plan = ed; if (await garder({...conf, plan}, "Plan enregistré.")) { ed = null; if (forme === "cartes") forme = "3d"; changer(forme); } }}, "Enregistrer"),
        el("button", {onclick: () => { ed = null; choisie = null; dessiner(true); }}, "Annuler"),
        existe() && el("button.lien", {onclick: async () => { if (confirm("Effacer le plan ? Les pièces et le programme ne changent pas.") && await garder({...conf, plan: []}, "Plan effacé.")) { ed = null; changer("cartes"); } }}, "Effacer le plan"))];
  }
  return {pieces, apres, modifie: () => !!ed};
})();
