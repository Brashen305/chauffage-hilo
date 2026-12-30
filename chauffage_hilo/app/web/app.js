"use strict";
const $ = s => document.querySelector(s);
const deg = v => v == null ? "–" : v.toLocaleString("fr-CA", {maximumFractionDigits: 1}) + "°";
const VUES = ["maison", "invitee", "programme", "reglages"];
const MODES = {observation: "Observation", automatique: "Automatique", scenes: "Scènes"};
let etat = null, conf = null, vue = "maison", enAttente = {}, brouillon = null, decouverte = null;

/* petit constructeur d'éléments : el("button.plein", {onclick}, "texte", enfant…) ; le texte n'est jamais lu comme du HTML */
function el(sel, props, ...enfants) {
  const [t, ...cls] = sel.split("."), e = document.createElement(t);
  if (cls.length) e.className = cls.join(" ");
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null) continue;
    if (k.startsWith("aria-") || k === "role" || k === "for") e.setAttribute(k, v); else e[k] = v;
  }
  e.append(...enfants.flat(Infinity).filter(x => x != null && x !== false));
  return e;
}
async function api(ch, corps, methode) {
  const r = await fetch("api/" + ch, corps === undefined ? {} : {method: methode || "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(corps)});
  if (r.status === 401) { location.reload(); throw new Error("Connexion requise"); }
  const d = await r.json();
  if (r.ok) return d;
  throw new Error(d.erreur || "Demande refusée");
}
let tDit;
function dire(t) { const d = $("#dit"); d.textContent = t; d.hidden = false; clearTimeout(tDit); tDit = setTimeout(() => d.hidden = true, 5500); }
async function agir(a) { try { const r = await api("action", a); etat = r.etat; dire(r.dit); } catch (e) { dire(e.message); } dessiner(); }
async function garder(c, dit) {
  try { conf = (await api("config", c, "PUT")).config; brouillon = null; dire(dit || "Enregistré."); await lire(); return true; } catch (e) { dire(e.message); return false; }
}
const copie = o => JSON.parse(JSON.stringify(o));
const heure = iso => { const d = new Date(iso); return d.getHours() + " h" + (d.getMinutes() ? " " + String(d.getMinutes()).padStart(2, "0") : ""); };
const jour = iso => { const d = new Date(iso), a = new Date(etat.maj); const n = Math.round((new Date(d).setHours(12) - new Date(a).setHours(12)) / 864e5);
  return n === 0 ? "aujourd'hui" : n === 1 ? "demain" : d.toLocaleDateString("fr-CA", {weekday: "long", day: "numeric", month: "long"}); };

/* ------------------------------------------------------------ entête et avis */
function entete() {
  $("#nom").textContent = etat.nom && etat.nom !== "Maison" ? etat.nom : "Chauffage";
  $("#dehors").textContent = etat.exterieur == null ? "" : `Dehors ${deg(etat.exterieur)}` + (etat.plus_froid != null && etat.plus_froid < etat.exterieur - 2 ? `, jusqu'à ${deg(etat.plus_froid)} d'ici demain` : "");
  const a = [];
  if (etat.demo) a.push(el("div.avis", null, "Démo : maison imaginaire, rien n'est branché."));
  if (etat.erreur) a.push(el("div.avis.alerte", null, etat.erreur));
  if (etat.configuree) {
    if (etat.mode === "observation") a.push(el("div.avis.alerte", null, "Mode observation : l'application regarde et apprend, sans rien commander. ",
      el("button.lien", {onclick: () => aller("reglages")}, "Changer de mode")));
    const d = etat.defi || {};
    if (d.phase) a.push(el("div.avis", null, `Défi Hilo en cours (${d.phase_dite}). Hilo gère les thermostats, le programme reprend à la fin.`));
    else if (d.prochains?.length) { const p = d.prochains[0]; a.push(el("div.avis", null, p.participe ? `Défi Hilo ${jour(p.debut)}, de ${heure(p.debut)} à ${heure(p.fin)}. Rien à faire.`
      : `Défi Hilo ${jour(p.debut)} de ${heure(p.debut)} à ${heure(p.fin)}, sans ta participation.`)); }
    if (etat.sejour) a.push(el("div.avis", null, `${etat.sejour.nom} est là jusqu'au ${new Date(etat.sejour.depart).toLocaleDateString("fr-CA", {day: "numeric", month: "long"})}.`));
  }
  $("#avis").replaceChildren(...a);
}

/* ------------------------------------------------------------ Maison */
function carte(p, fleches) {
  const v = enAttente[p.id]?.v ?? p.voulue ?? p.consigne, fige = etat.mode === "observation" || !p.disponible;
  const bouger = x => {
    const n = Math.min(p.max, Math.max(p.min, Math.round((v + x) * 2) / 2));
    clearTimeout(enAttente[p.id]?.t);
    enAttente[p.id] = {v: n, t: setTimeout(async () => { await agir({action: "piece", piece: p.id, consigne: n}); delete enAttente[p.id]; dessiner(); }, 1200)};
    dessiner();
  };
  return el("article.carte.piece", null,
    el("div.haut", null, el("h3", null, p.nom), p.chauffe ? el("span.chauffe", null, "chauffe") : null, fleches),
    el("div.temp", null, p.disponible ? deg(p.temperature) : "Muet"),
    el("p.petit.doux", null, p.disponible ? p.raison : "Le thermostat ne répond pas."),
    el("div.regl", null,
      el("button", {disabled: fige, onclick: () => bouger(-.5), "aria-label": `Baisser ${p.nom}`}, "−"),
      el("output", {"aria-label": "Consigne"}, deg(v)),
      el("button", {disabled: fige, onclick: () => bouger(.5), "aria-label": `Monter ${p.nom}`}, "+"),
      p.genre === "main" && etat.mode !== "observation" ? el("button.lien", {onclick: () => agir({action: "liberer", piece: p.id}), style: "width:auto;font-size:.875rem"}, "Annuler") : null));
}
function vMaison() {
  if (!etat.configuree) return assistant();
  const absent = etat.absence, fige = etat.mode === "observation";
  const b = [el("div.scenes", {role: "group", "aria-label": "Scènes"}, etat.scenes.filter(s => s.id !== "absence").map(s =>
    el("button", {disabled: fige, "aria-pressed": String(s.active), onclick: () => agir({action: "scene", scene: s.id})}, s.nom)),
    absent ? el("button.plein", {onclick: () => agir({action: "retour"})}, "Je reviens") : el("button", {disabled: fige, onclick: partir}, "Je pars"))];
  if (absent) b.push(el("p.doux", null, absent.retour ? `Absence jusqu'à ${jour(absent.retour * 1000)} ${heure(absent.retour * 1000)} : la maison sera chaude à cette heure.` : "Absence, jusqu'à « Je reviens »."));
  else if (etat.prochain) b.push(el("p.doux", null, `Prochaine scène : ${etat.prochain.scene}, ${jour(etat.prochain.quand)} à ${heure(etat.prochain.quand)}. `,
    etat.scene_main ? el("button.lien", {onclick: () => agir({action: "programme"})}, "Reprendre le programme") : null));
  if (Plan.modifie()) return Plan.pieces();
  b.push(...Plan.pieces().filter(Boolean));
  if (etat.compteur_w != null) b.push(el("p.doux.petit", null, `La maison consomme ${(etat.compteur_w / 1000).toLocaleString("fr-CA", {maximumFractionDigits: 1})} kW en ce moment.`));
  return b;
}
let depart = false;
function partir() { depart = true; dessiner(); }
function vDepart() {
  const r = el("input", {type: "datetime-local"});
  return el("div.carte", null, el("h3", null, "Je pars"), el("p.doux", null, "Toute la maison passe à la scène Absence. Avec une heure de retour, elle sera déjà chaude à l'arrivée."),
    el("div.grille", null, el("label.champ", null, "Retour (facultatif)", r)),
    el("div.rang", null, el("button.plein", {onclick: () => { depart = false; agir({action: "depart", retour: r.value || null}); }}, "Partir"), el("button", {onclick: () => { depart = false; dessiner(); }}, "Annuler")));
}

/* ------------------------------------------------------------ première configuration */
let choix = null;
async function chercher() { try { decouverte = await api("decouverte"); choix = null; } catch (e) { dire(e.message); decouverte = {thermostats: [], meteo: [], personnes: [], notifications: []}; } dessiner(true); }
function assistant() {
  if (!decouverte) { chercher(); return [el("p", null, "Recherche des thermostats…")]; }
  if (!decouverte.thermostats.length) return [el("div.carte", null, el("h3", null, "Aucun thermostat trouvé"),
    el("p", null, "Vérifier dans Home Assistant que l'intégration Hilo est installée et connectée (Paramètres > Appareils et services)."), el("button.plein", {onclick: chercher}, "Chercher encore"))];
  choix ??= {pieces: decouverte.thermostats.map(t => ({...t, garde: t.genre != null})), h: {lever: "06:30", depart: "08:00", retour: "17:00", coucher: "22:30", lever_fds: "08:00", coucher_fds: "23:00", maison_le_jour: false}};
  const h = (k, t) => el("label.champ", null, t, el("input", {type: "time", value: choix.h[k], onchange: e => choix.h[k] = e.target.value}));
  return [el("h2", {style: "margin-top:0"}, "Tes pièces"), el("p.doux", null, "Laisse décochés les planchers chauffants et tout ce que l'application ne doit jamais régler."),
    el("div.carte", null, choix.pieces.map(p => el("div.etape", null,
      el("input", {type: "checkbox", checked: p.garde, "aria-label": `Utiliser ${p.nom}`, onchange: e => p.garde = e.target.checked}),
      el("input", {value: p.nom, "aria-label": "Nom de la pièce", onchange: e => p.nom = e.target.value, style: "flex:1;min-width:140px"}),
      el("select", {"aria-label": "Genre de pièce", onchange: e => p.genre = e.target.value}, [["jour", "Pièce de jour"], ["chambre", "Chambre"], ["autre", "Autre"]].map(([v, t]) => el("option", {value: v, selected: v === (p.genre || "autre")}, t))),
      el("span.doux.petit", null, `${deg(p.temperature)} maintenant`)))),
    el("h2", null, "Une journée normale"),
    el("div.carte", null, el("h3", null, "La semaine"), el("div.grille", null, h("lever", "Lever"), h("depart", "Départ"), h("retour", "Retour"), h("coucher", "Coucher")),
      el("label.case", null, el("input", {type: "checkbox", checked: choix.h.maison_le_jour, onchange: e => choix.h.maison_le_jour = e.target.checked}), "Il y a quelqu'un à la maison pendant la journée"),
      el("h3", null, "La fin de semaine"), el("div.grille", null, h("lever_fds", "Lever"), h("coucher_fds", "Coucher"))),
    el("p", null, el("button.plein", {onclick: creer}, "Créer mon programme")), el("p.doux.petit", null, "Rien ne sera commandé tout de suite : l'application démarre en observation. Tout se modifie ensuite.")];
}
async function creer() {
  const pris = new Set(), pieces = choix.pieces.filter(p => p.garde).map(p => {
    const base = p.nom.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || "piece";
    let id = base, n = 2; while (pris.has(id)) id = `${base}_${n++}`; pris.add(id);
    return {id, nom: p.nom.trim(), climate: p.climate, puissance: p.puissance, genre: p.genre || "autre"}; });
  if (!pieces.length) return dire("Choisir au moins une pièce.");
  try {
    const prop = await api("proposer", {pieces, habitudes: choix.h});
    await garder({...(conf || {}), pieces: pieces.map(({genre, ...p}) => p), ...prop, mode: "observation", meteo: decouverte.meteo[0] || null, defi: decouverte.defi, compteur: decouverte.compteur},
      "C'est prêt. Vérifie les températures dans Programme.");
    aller("programme");
  } catch (e) { dire(e.message); }
}

/* ------------------------------------------------------------ Invitée */
const code = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), b => "abcdefghjkmnpqrstuvwxyz23456789"[b % 31]).join("");
const local = d => { const x = new Date(d); x.setMinutes(x.getMinutes() - x.getTimezoneOffset()); return x.toISOString().slice(0, 16); };
let sejour = null;
function adresse() {
  try { const a = localStorage.getItem("adresse"); if (a) return a; } catch { /* stockage refusé */ }
  if (!location.pathname.includes("ingress")) return location.origin + location.pathname.replace(/\/$/, "");
  return `http://${/^[\d.]+$|\.local$/.test(location.hostname) ? location.hostname : "homeassistant.local"}:8099`;
}
function vInvitee() {
  if (!conf || !etat.configuree) return [el("p.doux", null, "D'abord configurer les pièces.")];
  if (sejour) return [formSejour()];
  const b = conf.sejours.map((s, i) => {
    const lien = `${adresse()}/invite/${s.code}`, p = conf.pieces.find(x => x.id === s.piece);
    const date = d => new Date(d).toLocaleString("fr-CA", {weekday: "short", day: "numeric", month: "long", hour: "numeric", minute: "2-digit"});
    return el("div.carte", {style: "margin-bottom:12px"}, el("h3", null, `${s.nom}, ${p?.nom}${new Date(s.depart) < new Date() ? " (terminé)" : ""}`), el("p.doux", null, `Du ${date(s.arrivee)} au ${date(s.depart)}. ${deg(s.jour)} le jour, ${deg(s.nuit)} la nuit.`),
      el("div.rang", null, el("img.qr", {src: `api/qr/${s.code}?url=${encodeURIComponent(lien)}`, alt: "Code QR du lien de l'invitée"}),
        el("div", {style: "flex:1;min-width:220px"}, el("p.petit", null, "Ce lien lui permet de régler sa chambre, et rien d'autre, sur le Wi-Fi de la maison. Il s'active la veille de l'arrivée."), el("p.petit", {style: "word-break:break-all"}, lien),
          el("div.rang", null, el("button", {onclick: () => navigator.clipboard?.writeText(lien).then(() => dire("Lien copié."), () => dire("Copie impossible : sélectionne le lien.")) ?? dire("Sélectionne le lien pour le copier.")}, "Copier"),
            el("button", {onclick: () => { const a = prompt("Adresse de l'application sur le Wi-Fi de la maison", adresse()); if (a) { try { localStorage.setItem("adresse", a.replace(/\/$/, "")); } catch { /* rien */ } dessiner(true); } }}, "Changer l'adresse")))),
      el("div.rang", {style: "margin-top:12px"}, el("button", {onclick: () => { sejour = {...copie(s), i}; dessiner(true); }}, "Modifier"),
        el("button", {onclick: () => { const c = copie(conf); c.sejours.splice(i, 1); garder(c, "Séjour retiré."); }}, "Retirer")));
  });
  if (!b.length) b.push(el("p.doux", null, "Une invitée pour quelques jours ou plusieurs semaines ? Sa chambre sera prête à son arrivée, avec ses propres températures."));
  b.push(el("button.plein", {onclick: () => { const a = new Date(); a.setDate(a.getDate() + 1); a.setHours(17, 0); const d = new Date(a); d.setDate(d.getDate() + 14); d.setHours(11, 0);
    sejour = {nom: "", piece: (conf.pieces.find(p => /ami|invit/i.test(p.nom)) || conf.pieces.find(p => /chambre/i.test(p.nom)) || conf.pieces[0]).id, arrivee: local(a), depart: local(d), jour: 21, nuit: 19, lever: "07:00", coucher: "22:30", maison_occupee: true, garder_pendant_defis: false, code: code()}; dessiner(true); }}, "Ajouter un séjour"));
  return b;
}
function formSejour() {
  const s = sejour, c = (k, t, type, plus) => el("label.champ", null, t, el("input", {type, value: s[k], ...plus, onchange: e => s[k] = type === "number" ? +e.target.value : e.target.value}));
  const coche = (k, t) => el("label.case", null, el("input", {type: "checkbox", checked: s[k], onchange: e => s[k] = e.target.checked}), t), t = {min: 15, max: 25, step: .5};
  return el("div.carte", null, el("h3", null, s.i == null ? "Nouveau séjour" : "Modifier le séjour"),
    el("div.grille", null, c("nom", "Prénom", "text"), el("label.champ", null, "Chambre", el("select", {onchange: e => s.piece = e.target.value}, conf.pieces.map(p => el("option", {value: p.id, selected: p.id === s.piece}, p.nom)))),
      c("arrivee", "Arrivée", "datetime-local"), c("depart", "Départ", "datetime-local"), c("jour", "Le jour (°C)", "number", t), c("nuit", "La nuit (°C)", "number", t), c("lever", "Son lever", "time"), c("coucher", "Son coucher", "time")),
    coche("maison_occupee", "Elle est à la maison le jour : garder aussi les pièces communes au chaud en semaine"),
    coche("garder_pendant_defis", "Garder sa chambre au chaud pendant les défis Hilo (elle sort du défi, la récompense peut baisser un peu)"),
    el("div.rang", null, el("button.plein", {onclick: async () => { const {i, ...x} = s, n = copie(conf); i == null ? n.sejours.push(x) : n.sejours[i] = x; if (await garder(n, "Séjour enregistré.")) { sejour = null; dessiner(true); } }}, "Enregistrer"),
      el("button", {onclick: () => { sejour = null; dessiner(true); }}, "Annuler")));
}

/* ------------------------------------------------------------ Programme */
function vProgramme() {
  if (!conf || !etat.configuree) return [el("p.doux", null, "D'abord configurer les pièces.")];
  const c = brouillon ??= copie(conf), ids = Object.keys(c.scenes);
  const table = el("table", null, el("tr", null, el("th", null, "Pièce"), ids.map(s => el("th", null, c.scenes[s].nom))),
    c.pieces.map(p => el("tr", null, el("th", null, p.nom), ids.map(s => el("td", null, el("input", {type: "number", min: p.min, max: p.max, step: .5, value: c.scenes[s].temperatures[p.id] ?? "", "aria-label": `${p.nom}, ${c.scenes[s].nom}`,
      onchange: e => { if (e.target.value === "") delete c.scenes[s].temperatures[p.id]; else c.scenes[s].temperatures[p.id] = +e.target.value; }}))))));
  const prof = (k, t) => el("div.carte", null, el("h3", null, t), c.programme[k].map((e, i) => el("div.etape", null,
    el("input", {type: "time", value: e.heure, "aria-label": "Heure", onchange: x => e.heure = x.target.value}),
    el("select", {"aria-label": "Scène", onchange: x => e.scene = x.target.value}, ids.filter(s => s !== "absence").map(s => el("option", {value: s, selected: s === e.scene}, c.scenes[s].nom))),
    el("button.lien", {onclick: () => { c.programme[k].splice(i, 1); dessiner(true); }}, "Retirer"))),
    el("button", {onclick: () => { c.programme[k].push({heure: "12:00", scene: ids[0]}); dessiner(true); }}, "Ajouter une heure"));
  const date = el("input", {type: "date"});
  return [el("h2", {style: "margin-top:0"}, "Températures de chaque scène"), el("p.doux.petit", null, "Une case vide : cette scène ne touche pas à la pièce."), el("div.carte.defile", null, table),
    el("div.rang", {style: "margin-top:8px"}, el("button", {onclick: () => { const n = prompt("Nom de la nouvelle scène"); if (!n) return; const id = n.normalize("NFD").replace(/[^\w]+/g, "_").toLowerCase(); if (c.scenes[id]) return dire("Ce nom existe déjà."); c.scenes[id] = {nom: n, temperatures: {}}; dessiner(true); }}, "Ajouter une scène")),
    el("h2", null, "Programme"), etat.mode === "scenes" ? el("p.avis", null, "En mode Scènes, ce programme ne sert pas : tu choisis la scène toi-même.") : el("p.doux.petit", null, "L'heure est celle où la maison doit être chaude : l'application part d'avance selon la météo."),
    el("div.pieces", null, prof("semaine", "Semaine"), prof("fin_de_semaine", "Fin de semaine")),
    el("h2", null, "Congés"), el("div.carte", null, Object.keys(c.journees).sort().map(j => el("div.etape", null, new Date(j + "T12:00").toLocaleDateString("fr-CA", {weekday: "long", day: "numeric", month: "long"}), el("button.lien", {onclick: () => { delete c.journees[j]; dessiner(true); }}, "Retirer"))),
      el("div.etape", null, date, el("button", {onclick: () => { if (date.value) { c.journees[date.value] = "fin_de_semaine"; dessiner(true); } }}, "Suivre la fin de semaine ce jour-là"))),
    el("p", null, el("button.plein", {onclick: async () => { await garder({...conf, scenes: c.scenes, programme: c.programme, journees: c.journees}); dessiner(true); }}, "Enregistrer"), " ", el("button", {onclick: () => { brouillon = null; dessiner(true); }}, "Annuler"))];
}

/* ------------------------------------------------------------ Réglages */
let journal = null;
function vReglages() {
  if (!conf) return [];
  if (!decouverte) { chercher(); return [el("p", null, "Un instant…")]; }
  const m = (v, t, x) => el("label.case", null, el("input", {type: "radio", name: "mode", checked: conf.mode === v, disabled: !etat.configuree, onchange: () => garder({...conf, mode: v}, `Mode ${MODES[v]}.`).then(() => dessiner(true))}), el("span", null, el("strong", null, t), el("br"), el("span.doux.petit", null, x)));
  const liste = (k, t, vals) => el("label.champ", null, t, el("select", {onchange: e => garder({...conf, [k]: e.target.value || null})}, el("option", {value: ""}, "Aucun"), vals.map(v => el("option", {value: v, selected: v === conf[k]}, v))));
  return [el("h2", {style: "margin-top:0"}, "Qui décide ?"), el("div.carte", null,
      m("observation", "Observation", "L'application regarde et apprend, sans rien commander."), m("automatique", "Automatique", "Elle suit le programme et part d'avance selon la météo."), m("scenes", "Scènes", "Rien ne change tout seul : tu choisis la scène, au doigt ou à la voix.")),
    el("h2", null, "Absence automatique"), el("div.carte", null, decouverte.personnes.length ? [el("p.doux.petit", null, "Quand tous les téléphones cochés sont sortis depuis deux heures, la maison passe en absence. Elle se réchauffe au premier retour."),
      decouverte.personnes.map(p => el("label.case", null, el("input", {type: "checkbox", checked: conf.presence.includes(p.id), onchange: e => garder({...conf, presence: e.target.checked ? [...conf.presence, p.id] : conf.presence.filter(x => x !== p.id)})}), p.nom))] : "Aucune personne dans Home Assistant."),
    el("h2", null, "Branchements"), el("div.carte.grille", null, liste("meteo", "Météo", decouverte.meteo), liste("defi", "Défis Hilo", decouverte.defi ? [decouverte.defi] : conf.defi ? [conf.defi] : []), liste("notification", "Avis au téléphone", decouverte.notifications || [])),
    el("h2", null, "Pièces"), el("div.carte", null, etat.pieces.map(p => el("p", null, `${p.nom} : `, el("span.doux", null, p.appris ? "vitesse de chauffe apprise" : "apprentissage en cours (quelques jours de chauffage)"))),
      el("button", {onclick: () => { if (confirm("Refaire le choix des pièces et du programme ? Les réglages actuels seront remplacés.")) garder({...conf, pieces: [], scenes: {}, programme: {semaine: [], fin_de_semaine: []}, sejours: [], mode: "observation"}, "À refaire.").then(() => { decouverte = null; aller("maison"); }); }}, "Refaire la configuration")),
    el("h2", null, "Journal"), el("div.carte", null, journal ? el("ul.journal.petit", null, journal.slice(0, 40).map(j => el("li", null, el("span.doux", null, `${jour(j.le)} ${heure(j.le)} `), j.texte))) : el("button", {onclick: async () => { journal = await api("journal"); dessiner(true); }}, "Voir ce qui a été fait")),
    el("p.doux.petit", null, `Chauffage Hilo ${etat.version}. Projet personnel, sans lien avec Hilo ni Hydro-Québec.`)];
}

/* ------------------------------------------------------------ dessin */
function aller(v) { vue = v; depart = false; if (v !== "programme") brouillon = null; if (v === "reglages") journal = null; dessiner(true); scrollTo(0, 0); }
function dessiner(force) {
  if (!etat) return;
  entete();
  $("nav").hidden = !etat.configuree;
  if (!etat.configuree) vue = "maison";
  for (const v of VUES) { $("#v-" + v).hidden = v !== vue; document.querySelector(`nav [data-v=${v}]`).setAttribute("aria-selected", String(v === vue)); }
  /* les formulaires ne sont pas redessinés pendant qu'on écrit dedans */
  if (!force && (vue !== "maison" || !etat.configuree || depart && $("#v-maison input") || Plan.modifie())) return;
  const f = document.activeElement?.getAttribute?.("aria-label");
  const b = {maison: () => depart ? [vDepart()] : vMaison(), invitee: vInvitee, programme: vProgramme, reglages: vReglages}[vue]();
  $("#v-" + vue).replaceChildren(...b.flat().filter(Boolean));
  if (vue === "maison") Plan.apres();
  if (f) [...document.querySelectorAll("main button[aria-label], main input[aria-label]")].find(x => x.getAttribute("aria-label") === f)?.focus({preventScroll: true});
}
async function lire(premier) {
  try { etat = await api("etat"); if (premier || !conf) conf = (await api("config")).config; } catch (e) { if (etat) etat.erreur = "L'application ne répond pas."; else $("#avis").replaceChildren(el("div.avis.alerte", null, "L'application ne répond pas.")); }
  dessiner(premier === true);
}
document.querySelectorAll("nav button").forEach(b => b.onclick = () => aller(b.dataset.v));
lire(true); setInterval(lire, 15000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) lire(); });
