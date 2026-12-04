# Quadern de puros

App per al mòbil amb una còpia del **Quadern de puros** de Claude: https://sergimg18-ship-it.github.io/puros/

- Els puros, les notes i les fotos s'afegeixen a Claude. Cada nit, una tasca programada en fa una còpia aquí amb `sincronitza.py`.
- La còpia és **xifrada** (AES-256-GCM): `dades.enc` i `fotos/*.enc` no es poden llegir sense la clau. La clau no és en aquest repositori; el mòbil la rep un sol cop amb l'enllaç d'activació.
- `index.html` és la mateixa pàgina que el quadern de Claude, només de lectura; `app.js` li dona la còpia xifrada i `sw.js` desxifra les fotos i permet obrir l'app sense connexió.
