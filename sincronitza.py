#!/usr/bin/env python3
"""Còpia xifrada del Quadern de puros de Claude per a l'app del mòbil.

Els puros, les notes i les fotos són a la base de dades de l'artefacte de Claude. Aquest
script en desa una còpia XIFRADA en aquest repositori (que és públic): dades.enc i fotos/*.enc.
Només els pot llegir el mòbil que té la clau (l'app la rep amb l'enllaç d'activació).
La clau no és mai al repositori: es passa amb la variable d'entorn PUROS_CLAU.
S'executa des de l'arrel del repositori.

  PUROS_CLAU=... python3 sincronitza.py estat
      Llista els puros de la còpia actual (id i versió) i la versió de la pàgina amb què
      s'ha fet l'app. Serveix per saber què ha canviat a la base de dades.

  PUROS_CLAU=... python3 sincronitza.py fotos-pendents CANVIS.jsonl
      Diu quines fotos dels puros nous o canviats encara no són a la còpia.

  PUROS_CLAU=... python3 sincronitza.py foto ID FITXER
      Redueix la foto (1400 px de costat com a màxim), la xifra i la desa a fotos/ID.enc.

  PUROS_CLAU=... python3 sincronitza.py aplica CANVIS.jsonl [--esborra ID,ID]
      Afegeix o substitueix els puros de CANVIS.jsonl (una línia JSON per puro, tal com la
      dona la base de dades: id, data, updatedAt, version), treu els esborrats i les fotos
      que ja no fa servir cap puro, i torna a escriure dades.enc.

  python3 sincronitza.py app PAGINA.html --versio VERSIO
      Fa l'app (index.html) a partir de la pàgina de l'artefacte: hi afegeix la capçalera
      de l'app i la lectura de la còpia xifrada, i la deixa només de lectura.
"""
import base64
import datetime
import io
import json
import os
import re
import sys

ARREL = os.path.dirname(os.path.abspath(__file__))
DADES = os.path.join(ARREL, "dades.enc")
FOTOS = os.path.join(ARREL, "fotos")
APP = os.path.join(ARREL, "app.json")
INDEX = os.path.join(ARREL, "index.html")
MARCA = b"PUR1"
COSTAT_MAX = 1400
ID_FOTO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~-]{5,127}$")


def falla(msg, codi=1):
    print("ERROR: " + msg)
    sys.exit(codi)


def ara():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Europe/Madrid")).isoformat(timespec="minutes")
    except Exception:
        return datetime.datetime.now().isoformat(timespec="minutes")


def clau():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    v = os.environ.get("PUROS_CLAU", "").strip()
    if not v:
        falla("falta la clau (variable d'entorn PUROS_CLAU)")
    try:
        k = base64.urlsafe_b64decode(v + "=" * (-len(v) % 4))
    except Exception:
        falla("la clau no és vàlida")
    if len(k) != 32:
        falla("la clau no és vàlida (han de ser 32 bytes)")
    return AESGCM(k)


def xifra(aes, dades):
    iv = os.urandom(12)
    return MARCA + iv + aes.encrypt(iv, dades, None)


def desxifra(aes, blob):
    if blob[:4] != MARCA:
        raise ValueError("format desconegut")
    return aes.decrypt(blob[4:16], blob[16:], None)


def llegeix_dades(aes):
    if not os.path.exists(DADES):
        return {"puros": []}
    try:
        return json.loads(desxifra(aes, open(DADES, "rb").read()).decode("utf-8"))
    except Exception:
        falla("no s'ha pogut desxifrar dades.enc: la clau no és la d'aquesta còpia")


def app_info():
    try:
        return json.load(open(APP, encoding="utf-8"))
    except Exception:
        return {}


def ordre_estat():
    aes = clau()
    d = llegeix_dades(aes)
    info = app_info()
    print("pàgina: %s" % (info.get("versio_pagina") or "cap"))
    print("còpia: %s · %d puros" % (d.get("sincronitzat") or "mai", len(d["puros"])))
    for p in sorted(d["puros"], key=lambda x: x["id"]):
        print("%s\tversió %s\t%s" % (p["id"], p.get("version"), p.get("updatedAt", "")))


def llegeix_canvis(fitxer):
    if not os.path.exists(fitxer):
        falla("no trobo " + fitxer)
    canvis = []
    for n, linia in enumerate(open(fitxer, encoding="utf-8"), 1):
        linia = linia.strip()
        if not linia:
            continue
        try:
            o = json.loads(linia)
        except Exception as e:
            falla("la línia %d de %s no és JSON vàlid: %s" % (n, fitxer, e))
        if not isinstance(o, dict) or not isinstance(o.get("id"), str) or not isinstance(o.get("data"), dict):
            falla("la línia %d no té id i data" % n)
        canvis.append({"id": o["id"], "version": o.get("version"), "updatedAt": o.get("updatedAt", ""), "data": o["data"]})
    return canvis


def fotos_de(p):
    f = p.get("data", {}).get("fotos")
    return [x for x in f if isinstance(x, str) and ID_FOTO.match(x)] if isinstance(f, list) else []


def ordre_fotos_pendents(fitxer):
    canvis = llegeix_canvis(fitxer)
    falten = []
    for p in canvis:
        for f in fotos_de(p):
            if not os.path.exists(os.path.join(FOTOS, f + ".enc")) and f not in falten:
                falten.append(f)
    print("FALTEN: " + (" ".join(falten) if falten else "cap"))


def ordre_foto(fid, fitxer):
    from PIL import Image, ImageOps
    if not ID_FOTO.match(fid):
        falla("id de foto no vàlid: " + fid)
    if not os.path.exists(fitxer):
        falla("no trobo " + fitxer)
    aes = clau()
    try:
        im = Image.open(fitxer)
        im = ImageOps.exif_transpose(im).convert("RGB")
    except Exception as e:
        falla("no és una imatge que es pugui llegir: %s" % e)
    im.thumbnail((COSTAT_MAX, COSTAT_MAX), Image.LANCZOS)
    sortida = io.BytesIO()
    im.save(sortida, "JPEG", quality=82, optimize=True, progressive=True)
    os.makedirs(FOTOS, exist_ok=True)
    with open(os.path.join(FOTOS, fid + ".enc"), "wb") as f:
        f.write(xifra(aes, sortida.getvalue()))
    print("OK foto %s (%dx%d, %d KB)" % (fid, im.width, im.height, len(sortida.getvalue()) // 1024))


def ordre_aplica(fitxer, esborra):
    aes = clau()
    d = llegeix_dades(aes)
    canvis = llegeix_canvis(fitxer) if fitxer else []
    per_id = {p["id"]: p for p in d["puros"]}
    nous = sum(1 for p in canvis if p["id"] not in per_id)
    for p in canvis:
        per_id[p["id"]] = p
    tretes = [i for i in esborra if per_id.pop(i, None) is not None]
    puros = sorted(per_id.values(), key=lambda x: x["id"])
    # fotos: les que ja no fa servir cap puro s'esborren; les que falten es diuen
    usades = {f for p in puros for f in fotos_de(p)}
    os.makedirs(FOTOS, exist_ok=True)
    sobrants = [f[:-4] for f in os.listdir(FOTOS) if f.endswith(".enc") and f[:-4] not in usades]
    for f in sobrants:
        os.remove(os.path.join(FOTOS, f + ".enc"))
    falten = sorted(f for f in usades if not os.path.exists(os.path.join(FOTOS, f + ".enc")))
    nou = {"sincronitzat": ara(), "puros": puros}
    abans = {"puros": d["puros"]}
    if abans["puros"] == puros and not sobrants:
        print("CAP CANVI: la còpia ja estava al dia (%d puros)" % len(puros))
        return
    with open(DADES, "wb") as f:
        f.write(xifra(aes, json.dumps(nou, ensure_ascii=False, separators=(",", ":")).encode("utf-8")))
    print("OK dades.enc · %d puros (%d nous, %d canviats, %d esborrats) · %d fotos esborrades"
          % (len(puros), nous, len(canvis) - nous, len(tretes), len(sobrants)))
    if falten:
        print("ATENCIÓ: falten aquestes fotos (l'app hi posarà el dibuix del puro): " + " ".join(falten))


# ---------- l'app ----------
CAPCALERA_APP = """<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" type="image/png" href="icon-192.png">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
<meta name="theme-color" content="#3a1a10">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Puros">
<link rel="stylesheet" href="app.css">
<script src="app.js"></script>
"""
PEU_APP = '<p class="sinc" id="app-sinc" hidden></p>\n  </footer>'
URL_QUADERN = "https://claude.ai/artifact/MHJzNQqB21rUzAkGmrZXgi"
BOTO_CLAUDE = ('    <a class="btn principal" id="app-a-claude" href="' + URL_QUADERN + '" target="_blank" rel="noopener">\n'
               '      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M9 2h5v5M14 2 7.5 8.5M12 9.5V13a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h3.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>\n'
               '      Actualitza a Claude\n    </a>\n  </header>')


def ordre_app(pagina, versio):
    if not os.path.exists(pagina):
        falla("no trobo " + pagina)
    s = open(pagina, encoding="utf-8").read()
    canvis = [
        ('const urlFoto = id => "/_blob/" + id;', 'const urlFoto = id => "_blob/" + id;'),
        ("  potEscriure: true,\n", "  potEscriure: false,\n"),
        ("<head>\n", "<head>\n" + CAPCALERA_APP),
        ("  </footer>", PEU_APP),
        ("  </header>", BOTO_CLAUDE),
    ]
    for vell, nou in canvis:
        if s.count(vell) != 1:
            falla("la pàgina de l'artefacte ha canviat i no trobo «%s»: cal revisar l'app a mà" % vell.strip()[:60])
        s = s.replace(vell, nou)
    if "window.claude" not in s or "<title>" not in s:
        falla("no sembla la pàgina del Quadern de puros")
    with open(INDEX, "w", encoding="utf-8") as f:
        f.write(s)
    info = app_info()
    info.update({"versio_pagina": versio, "app_feta": ara()})
    with open(APP, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("OK index.html fet amb la pàgina %s" % versio)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["estat"]:
        ordre_estat()
    elif len(a) == 2 and a[0] == "fotos-pendents":
        ordre_fotos_pendents(a[1])
    elif len(a) == 3 and a[0] == "foto":
        ordre_foto(a[1], a[2])
    elif a and a[0] == "aplica" and len(a) in (2, 4):
        esb = []
        if len(a) == 4:
            if a[2] != "--esborra":
                falla("ús: aplica CANVIS.jsonl [--esborra ID,ID]")
            esb = [x for x in a[3].split(",") if x]
        ordre_aplica(a[1] if a[1] != "-" else None, esb)
    elif len(a) == 4 and a[0] == "app" and a[2] == "--versio":
        ordre_app(a[1], a[3])
    else:
        print(__doc__)
        sys.exit(1)
