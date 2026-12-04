/* Quadern de puros · app del mòbil
   La pàgina és la mateixa que la de l'artefacte de Claude. Aquí aquest fitxer fa el paper de
   Claude: li dona la còpia XIFRADA del quadern (dades.enc), només de lectura. Les fotos
   (fotos/*.enc) les desxifra el service worker (sw.js) quan la pàgina demana _blob/ID.
   La clau arriba un sol cop amb l'enllaç d'activació (#clau=...) i es queda en aquest mòbil. */
(function () {
  "use strict";
  var CLAU_LS = "puros:clau";
  var FONS_COLOR = { cedre: "#BF8C61", caoba: "#492316", cuir: "#492B1B", feltre: "#1D4D38" };

  /* ---------- la clau ---------- */
  function desaClauIDB(v) {
    return new Promise(function (ok) {
      try {
        var r = indexedDB.open("puros-app", 1);
        r.onupgradeneeded = function () { r.result.createObjectStore("k"); };
        r.onsuccess = function () {
          var tx = r.result.transaction("k", "readwrite");
          tx.objectStore("k").put(v, "clau");
          tx.oncomplete = function () { ok(true); };
          tx.onerror = function () { ok(false); };
        };
        r.onerror = function () { ok(false); };
      } catch (e) { ok(false); }
    });
  }
  function bytes(b64) {
    var s = atob(b64.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((b64.length + 3) % 4));
    var u = new Uint8Array(s.length);
    for (var i = 0; i < s.length; i++) u[i] = s.charCodeAt(i);
    return u;
  }

  var m = /(?:^#|&)clau=([A-Za-z0-9_-]{40,})/.exec(location.hash);
  var clauText = null;
  if (m) {
    clauText = m[1];
    try { localStorage.setItem(CLAU_LS, clauText); } catch (e) { /* sense memòria local */ }
    history.replaceState(null, "", location.pathname + location.search);
  } else {
    try { clauText = localStorage.getItem(CLAU_LS); } catch (e) { /* sense memòria local */ }
  }
  var clauDesada = clauText ? desaClauIDB(clauText) : Promise.resolve(false);
  var clau = null;
  if (clauText && window.crypto && crypto.subtle) {
    try { clau = crypto.subtle.importKey("raw", bytes(clauText), "AES-GCM", false, ["decrypt"]); }
    catch (e) { clau = null; }
  }

  /* ---------- el service worker (desxifra les fotos i guarda la còpia per quan no hi ha connexió) ---------- */
  var swLlest = new Promise(function (ok) {
    if (!("serviceWorker" in navigator)) return ok(false);
    navigator.serviceWorker.register("sw.js").catch(function () { ok(false); });
    if (navigator.serviceWorker.controller) return ok(true);
    navigator.serviceWorker.addEventListener("controllerchange", function () { ok(true); });
    setTimeout(function () { ok(!!navigator.serviceWorker.controller); }, 6000);
  });

  /* ---------- la còpia del quadern ---------- */
  function desxifra(buf) {
    var b = new Uint8Array(buf);
    if (b.length < 32 || b[0] !== 80 || b[1] !== 85 || b[2] !== 82 || b[3] !== 49) return Promise.reject(new Error("format"));
    return clau.then(function (k) { return crypto.subtle.decrypt({ name: "AES-GCM", iv: b.slice(4, 16) }, k, b.slice(16)); });
  }
  function carrega() {
    return fetch("dades.enc", { cache: "no-cache" })
      .then(function (r) { if (!r.ok) throw new Error("http " + r.status); return r.arrayBuffer(); })
      .then(desxifra)
      .then(function (buf) { return JSON.parse(new TextDecoder().decode(buf)); });
  }
  function nomesLectura() {
    var no = function () { return Promise.reject({ code: "read_only" }); };
    return { set: no, update: no, delete: no };
  }
  var db = {
    collection: function () {
      return {
        doc: nomesLectura,
        limit: function () {
          return {
            onSnapshot: function (cb, err) {
              if (!clau) { activacio(false); return function () {}; }
              Promise.all([carrega(), swLlest, clauDesada]).then(function (r) {
                var d = r[0];
                sincronitzat(d.sincronitzat);
                cb({ docs: (d.puros || []).map(function (p) { return { id: p.id, data: function () { return p.data; } }; }), metadata: { fromCache: false } });
              }).catch(function (e) {
                if (e && (e.name === "OperationError" || e.message === "format")) activacio(true);
                else if (err) err(e);
              });
              return function () {};
            },
          };
        },
      };
    },
    doc: nomesLectura,
  };
  window.claude = {
    use: function (nom) {
      if (nom === "db") return Promise.resolve(db);
      if (nom === "user") return Promise.resolve({ canEdit: function () { return Promise.resolve(false); } });
      return Promise.resolve(null);
    },
  };

  /* ---------- pantalles i detalls de l'app ---------- */
  function sincronitzat(iso) {
    var el = document.getElementById("app-sinc");
    if (!el || !iso) return;
    var d = new Date(iso);
    if (isNaN(d)) return;
    var dia = new Intl.DateTimeFormat("ca-ES", { day: "numeric", month: "short" }).format(d);
    var hora = new Intl.DateTimeFormat("ca-ES", { hour: "2-digit", minute: "2-digit" }).format(d);
    el.textContent = "Còpia del quadern de Claude · " + dia + ", " + hora;
    el.hidden = false;
  }
  function activacio(incorrecta) {
    if (document.querySelector(".activa")) return;
    var capa = document.createElement("div");
    capa.className = "activa";
    capa.innerHTML = '<div class="tapa"><img src="icon-192.png" alt="" width="96" height="96">' +
      "<h2>Quadern <em>de</em> puros</h2><p></p></div>";
    capa.querySelector("p").textContent = incorrecta
      ? "La clau d'aquest mòbil no obre la còpia del quadern. Torna a obrir l'enllaç d'activació que t'ha passat Claude."
      : "Per veure el quadern en aquest mòbil, obre un cop l'enllaç d'activació que t'ha passat Claude.";
    document.body.appendChild(capa);
  }
  // La barra de dalt del mòbil pren el color del fons de la caixa.
  function barra() {
    var c = FONS_COLOR[document.documentElement.getAttribute("data-fons")];
    var meta = document.querySelector('meta[name="theme-color"]');
    if (c && meta) meta.setAttribute("content", c);
  }
  try { new MutationObserver(barra).observe(document.documentElement, { attributes: true, attributeFilter: ["data-fons"] }); } catch (e) { /* res */ }
  document.addEventListener("DOMContentLoaded", barra);
})();
