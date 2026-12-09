---
name: bim-knowledge
description: >-
  BIM-modellørens videnbase og værktøj: bygger, kontrollerer, tegner og redigerer IFC-modeller
  (IFC4) af huse med en deterministisk værktøjskæde (modelspec i YAML → IfcOpenShell → IFC),
  afkodning af scannede tegninger (PDF-oversigt, pixelgitter, kalibrering, kontrol af aflæste mål),
  sammenligning af tegning og model, kontrol mod buildingSMART-regler, IDS, kollisioner og
  BBR-arealer, planer/snit/facader/3D som PNG og redigering af fremmede IFC-filer. Bruges af
  bim-modeller, bim-comparer og bim-lookup og direkte, når nogen vil have en BIM- eller IFC-model af et
  hus, tegninger eller arealer fra en model, eller vil åbne, kontrollere eller rette en IFC-fil.
---

# BIM-modellør – videnbase og værktøj

## Værktøjet
```
BIM="${CLAUDE_PLUGIN_ROOT}/skills/bim-knowledge/scripts/bim.py"
python3 "$BIM" setup          # første gang: eget Python-miljø i ~/.local/share/byg-bim/venv (≈15 s)
```
Er `${CLAUDE_PLUGIN_ROOT}` ikke udfoldet, så find scriptet med Glob `**/bim-knowledge/scripts/bim.py` under `~/.claude/plugins/`.

| Kommando | Gør | Tid |
|---|---|---|
| `pdf <fil.pdf> --overview` · `pdf <fil.pdf> --pages 23,25 --dpi 200 --out <mappe>` | Kontaktark over alle sider · rasterisering af tegningssider | 2–10 s |
| `grid <png> [--crop x0,y0,x1,y1] [--step 50] [--zoom 2]` | Pixelgitter i originale koordinater til aflæsning af punkter og mål | < 1 s |
| `lines <png> --crop x0,y0,x1,y1 [--fraction 0.5]` | Præcise pixelpositioner af lodrette og vandrette streger i et smalt udsnit (vægflader, lysninger, hjælpelinjer) – til kalibreringspunkter og målenes fod | < 1 s |
| `scale --cal "x1,y1,x2,y2=mm;…" [--measured …]` | Målestok fra kendte mål (X og Y hver for sig) | < 1 s |
| `decode template` · `decode check <decoding.yaml>` | Skabelon med alle nøgler · kontrol af afkodningen: format, kalibrering (rest, skala mod målestok), hvert aflæst mål mod afstanden på tegningen, målkæders sum | < 1 s |
| `propose <model.yaml> <navn>` · `merge <forslag.yaml> [--dry-run] [--note …]` | Ny forslagsfil oven på hovedmodellen · godkendt forslag ind i hovedmodellen (kun berørte elementer, historik, konfliktstop) | < 2 s |
| `rebase <forslag.yaml> [--force]` | Flyt et forslag op på den nuværende hovedmodel, når en anden chat har flettet; stopper ved konflikt (samme element ændret begge steder) | < 1 s |
| `apply <forslag.yaml> [--note …]` | **Hurtig rettelse:** rebase → byg → tjek → flet → byg hovedmodellen i ét kald. Fletter kun, hvis forslaget bygger uden fejl og `check` ikke giver nye fejl i forhold til hovedmodellen | 3–6 s |
| `serve <sagsmappe>/bim [--port 8765]` | Lokal 3D-visning i browseren: genbygger og viser hovedmodel og forslag, så snart en chat ændrer dem; klik vælger elementer (Ctrl-klik: flere); **Review** viser forskellen mod hovedmodellen i 3D, og **Approve** fletter forslaget ind | kører, til Ctrl+C |
| `snapshot <sagsmappe>/bim [--single]` | Hovedmodellen og hvert åbent forslag som telefonvisning i `out/phone/` (`index.html`, `model.json` med hovedmodel og elementdata og én `proposal-<navn>.json` pr. forslag med dets forskel mod hovedmodellen; `--single`: én fil). Et forslag, der ikke kan bygges, udelades og nævnes – offentliggøres som privat Artifact med skill `publish` | 1–3 s pr. model |
| `selection <sagsmappe>/bim` | Det, brugeren har valgt i visningen: tag, klasse, etage og spec-elementet, som det står i filen nu | < 1 s |
| `property-card <model.yaml> [--check] [--import <kort.md>]` | Ejendomskortet genereret fra hovedmodellens `fakta:` (`references/spec.md`, "Ejendomskort fra hovedmodellen") | < 1 s |
| `build <model.yaml> [--out fil.ifc]` | Spec → IFC + `<navn>.byg.json`. SPEC-FEJL vises samlet med sti til feltet | < 1 s |
| `check <fil.ifc> [--draw]` | Skema/EXPRESS, buildingSMART-regler, geometri, kollisioner, Status/materialer, kildefordeling, arealer mod BBR, IDS. Skriver `<navn>.check.md` | 1–3 s |
| `compare <fil.ifc> <decoding.yaml> [--view V1] [--out <mappe>]` | Modellen tegnet i tegningens pixelramme: original · model · overlay (hele visningen og fliser) + automatisk sammenligning af alle afkodede mål, rum, åbninger og vægtykkelser med modellen | 3–10 s |
| `draw <fil.ifc> plan|section|elevation|3d|all [--storey] [--line] [--side] [--id] [--dims]` | Plan (snit +1 m), lodret snit, facader, 3D | 2–8 s |
| `export <fil.ifc> [--out <fil.glb>] [--transparent <glob>…] [--alpha 0.15]` | 3D til webvisning (model-viewer, three.js): glTF i modellens farver, uden rum og huller; `--transparent` gør elementer (id/Tag-glob, fx `"*-YV.1"`) gennemsigtige | 1–3 s |
| `measure <fil.ifc|model.yaml> <id> [<id2>]` · `--space <navn>` · `--storey <navn>` | Mål i mm i ét kald: væg (længde, tykkelse, højde, inder-/yderflade, åbninger), rum (indvendige mål, areal), fri afstand mellem to elementer, alle vægge på en etage – altid med kilden. En `model.yaml` bygges først, så målet er fra den aktuelle model | < 1 s |
| `elplan <fil.ifc|model.yaml> [--out <fil.md>]` | El-plan pr. rum: punktliste, stikkontakter mod § 57 (BEK 1082/2016, inkl. køkken ≥ 3 på ≥ 2 kredse), afbrydertype pr. lysgruppe og fund (lamper uden gruppe, grupper uden betjening). Exit 1 ved mangler | < 1 s |
| `info` · `show <id>` · `find "<selector>"` · `diff <gammel> <ny>` | Inspektion og ændringer | < 5 s |

Udskrifterne er korte med vilje. Detaljer står i filerne – læs dem kun, når udskriften ikke er nok.

## Metoder
- **Tegningsimport** (PDF → afkodning → model → uafhængig sammenligning → rettelse, højst 3 runder): skill `drawing-import`. Hovedtråden orkestrerer; `bim-modeller` afkoder og bygger; `bim-comparer` sammenligner. Afkodningens format: `references/decoding.md`.
- **Ny model uden tegninger** (opmåling, fotos, BBR): spec direkte efter `references/spec.md`.
- **Ændringer i en eksisterende model:** altid som forslag oven på hovedmodellen – `propose` → byg/kontrol → `merge` efter godkendelse (`references/spec.md`, "Hovedmodel og forslag"). Hovedmodellen rettes aldrig direkte.
- **Hurtige rettelser og parallelle chats:** se nedenfor.
- **Renovering:** projektspec med `basis:` (`references/spec.md`, "Renovering") – også et forslag; den valgte variant flettes ind.
- **Fremmed IFC:** kopi → `info`/`check` → ret efter `references/editing.md` → `diff` → `check`.

## Filer i sagen
```
<sagsmappe>/bim/model.yaml                     hovedmodellen – eneste source of truth (ændres kun med `merge`)
<sagsmappe>/bim/proposals/<navn>.yaml          forslag/varianter oven på hovedmodellen (her arbejdes der)
<sagsmappe>/bim/selection.json                 det valgte i visningen (bim.py serve) – læses med `selection`
<sagsmappe>/bim/published.json                 linket til den offentliggjorte telefonvisning (skill `publish`)
<sagsmappe>/bim/out/phone/                     telefonvisningens filer (bim.py snapshot) – genereret
<sagsmappe>/bim/history/                       versioner før/efter hver fletning, flettede forslag, merge-log.md
<sagsmappe>/bim/sources/<K-id>/                sider som PNG, gitter, beskæringer og decoding.yaml
<sagsmappe>/bim/out/<property-id>.ifc          genereret – aldrig håndredigeret (+ .byg.json, .check.md)
<sagsmappe>/bim/out/drawings/                  planer, snit, facader, 3D
<sagsmappe>/bim/comparison/<K-id>-<visning>-r<n>/   sammenligningsbilleder og -tabeller pr. runde
<sagsmappe>/bim/in/                            fremmede originalfiler (urørte)
```

## Referencer
| Fil | Indhold | Læs når |
|---|---|---|
| `references/spec.md` | Modelspecens format: sektioner, felter, konventioner, art-tabel, mønstre, renovering | Altid, når du skriver eller retter model.yaml |
| `references/decoding.md` | Afkodning af tegninger: format, fremgangsmåde, kalibrering, faldgruber i gamle tegninger | Tegningsimport |
| `references/comparison.md` | Sammenligningens metode, kategorier, alvor og JSON-svar | bim-comparer; rettelser efter sammenligning |
| `references/practice.md` | LOIN for husmodeller, koordinater og koter, danske byggemål, modelleringsregler | Opstart, tvivl om detaljering |
| `references/editing.md` | Fremmede IFC-filer: ifcquery/ifcedit, IfcOpenShell 0.9-opskrifter, ifcpatch | Redigering af andres filer, nødudgang |
| `references/standards.md` | IFC/ISO, buildingSMART-regler, IDS, LOIN, danske forhold – status V/T | Krav, aflevering til fagfolk |
| `references/checklists.md` | Før modellering, pr. etage, før aflevering, fremmed fil | KS og aflevering |
| `references/lessons.md` | Verificerede faldgruber i værktøj og modellering | Altid – hurtigt skim |

## Hurtige rettelser og parallelle chats
Til små, entydige ændringer, som brugeren beder om direkte – typisk med et element valgt i visningen ("gør den valgte væg 150 mm", "flyt det valgte rør 200 mm mod nord"):
1. `selection <sagsmappe>/bim` – hvad er valgt (spec-elementet står i udskriften; et tag som `K-YV.1` er segment 1 af spec-elementet `K-YV`).
2. `propose <sagsmappe>/bim/model.yaml <kort navn>` – hver chat sit eget forslag, så flere chats kan arbejde på samme model samtidig.
3. Skriv kun ændringen i forslaget, og kør `apply <forslaget>`. Visningen viser forslaget, mens du skriver, og hovedmodellen, når det er flettet.
4. Fejler `apply`, så ret forslaget og kør det igen. Ved `KONFLIKT` har en anden chat ændret det samme element: læs elementet i hovedmodellen, ret forslaget, og kør `rebase --force` og derefter `apply`.

Brug ikke den hurtige vej til ændringer, der indarbejder andre fags løsninger eller er beslutningsgrundlag (fx projektversioner til tilbud eller ansøgning), og ikke til tegningsimport. De går gennem `bim-modeller` og kontrollen (skill `drawing-import`, `references/spec.md`). Fletninger er serialiseret med en lås, så to chats aldrig overskriver hinanden.

**Review og Approve i visningen:** vælg et forslag i Model-listen. *Review* (R) viser forskellen mod hovedmodellen i 3D – nye elementer grønne, ændrede orange (den gamle udgave svagt rødt), nedrevne og fjernede røde, resten gennemsigtigt – og en liste, hvor et klik zoomer til elementet. *Approve* (grøn, øverst til højre) åbner Review, hvis det ikke er åbent – næste klik godkender – og kører derefter samme port som `apply` (rebase, byg, tjek) og fletter forslaget ind; afvises det, vises fejlene i siden. Det er brugerens egen godkendelse – brug den ikke på en leverance, der stadig er i kontrolløkken (projektlederen fletter den, når kontrollen har godkendt).

**Visningen:** `/byg-bim:viewer [sag]` starter den i baggrunden fra en chat; direkte: `python3 "$BIM" serve <sagsmappe>/bim` åbner browseren på `http://127.0.0.1:8765/`. Kører visningen allerede for sagen, genbruges den; ellers tages den første ledige port fra 8765. Den kan ligge ved siden af chatten – i Claude-appens forhåndsvisning eller i VS Code's *Simple Browser*. Valget gemmes i `bim/selection.json`, og knappen *Kopiér* (eller Ctrl/⌘+C) giver en tekst, der kan sættes ind i en hvilken som helst chat. *Fremhæv valg og ændringer* (G) gør resten gennemsigtig, så indvendige ændringer i et forslag kan ses. *Målebånd* (M) måler den rette afstand mellem to klik i mm (samt vandret og lodret andel): punktet fanger et hjørne, ellers en kant, ellers ligger det på fladen under markøren, og det, båndet har fat i, lyser grønt – kanten i hele sin længde eller fladens omrids (ingen udfyldning); målet er punkt til punkt som i gængse BIM-viewere; med *Vinkelret* (P) måles vinkelret på den flade, der klikkes på (kant → flade og flade → flade giver den frie afstand); stregen står, til næste måling, Esc (én gang: forfra, to gange: værktøjet væk) eller modelskift. Målet er et opslag i visningen – det gemmes ikke og er ikke en kilde til modellen. Skjulte elementer, valget og kameraet følger med, når der skiftes mellem hovedmodel og forslag (samme tag = samme element), og siden genindlæser selv, når visningen opdateres; serveren genstarter selv, når dens egen kode ændres. Visningen (kamera, model, skjulte elementer og etager, valg, fremhævning) gemmes i browseren pr. sag og er der igen efter genindlæsning og i en ny fane. Hjulet zoomer lige frem i kameraets retning (Shift: hurtigt), dobbeltklik gør punktet til omdrejningspunkt, piletasterne flytter visningen (Shift: hurtigt, Alt+↑↓: frem/tilbage), et klik på det valgte element fravælger det, dobbeltklik ændrer ikke valget, H eller Ctrl+H skjuler det valgte (Shift: vis alle), og Ctrl/⌘+Z fortryder skjul, vis alle, etager, fremhævning og valg (Shift+Ctrl/⌘+Z gentager) – kun i visningen, aldrig i modellen. Visningen henter three.js fra jsdelivr og kræver derfor net første gang.

**På telefonen:** `/byg-bim:publish [sag]` lægger en kopi af hovedmodellen og sagens åbne forslag op som én privat claude.ai-Artifact (`bim.py snapshot` + skill `publish`) og opdaterer den samme hver gang. Siden åbner i hovedmodellen; er der forslag med, vælges de i *Model* over knapperne (et forslag hentes først, når det vælges), og i et forslag er nyt grønt, ændret orange, nedrives og fjernet rødt som i den lokale visnings Review, med mærket *not approved* på modellen, så et forslag kan ses på telefonen, før det godkendes ved computeren. Siden er til fingre: én finger drejer, to zoomer og flytter, et tryk viser bygningsdelens mål, kilde og spec-linje, og målebåndet giver afstanden mellem to tryk (punktet hopper til nærmeste hjørne, ellers nærmeste kant – også når fingeren rammer lige ved siden af; en valgt kant lyser op, og målet er den korteste afstand mellem det valgte: vinkelret mellem to parallelle kanter eller flader og fra et hjørne til en kant eller flade – er de to ikke parallelle, måles mellem de to trykpunkter, og siden siger det; vandret og lodret vises også; er én bygningsdel valgt, når målebåndet tændes, vises dens mål og kassen om den, og hvert tryk måler den korteste afstand fra dens midte til den kant eller flade, der trykkes på). Et tryk på det valgte fravælger det. Alle knapper ligger i en bjælke lige under modellen, og detaljerne står under den. Tastaturets genveje har en finger: hold fingeren på en del for at vælge flere (Ctrl-klik), *Highlight* gør resten gennemsigtigt (G), skjul og *Show hidden* (H), fortryd (Ctrl+Z) og vis hele (F); åbnes siden på en computer, virker tasterne også (og M for mål). Sidens tekst er engelsk efter brugerens ønske, og knapper med en entydig funktion er ikoner (vis hele, mål, etager, kopiér, skjul, fortryd). Den er en kopi uden forbindelse til computeren – intet valg til chatten ud over kopiér-knappen, ingen Review, ingen Approve. Har sagen en `published.json`, skriver `merge` og `apply` linjen `TELEFONVISNING: …`, når hovedmodellen er ændret, og `propose`, når et forslag er oprettet: hovedtråden opdaterer så kopien med skill `publish` uden at spørge – efter en fletning straks, for et forslag når det er klar til at blive set, rettet eller trukket tilbage.

## Visning hos brugeren
Gratis viewere til Mac: **BIMcollab Zoom** (gratis tilstand) og **Open IFC Viewer** (ODA); desuden **Bonsai** i Blender og webviewere bygget på web-ifc (filen bliver lokalt i browseren). Ved aflevering til fagfolk: upload IFC-filen til **validate.buildingsmart.org** (gratis login) for den officielle kontrol.

## Brug uden subagent
Kører du ikke som `bim-modeller`, så læs `${CLAUDE_PLUGIN_ROOT}/agents/bim-modeller.md` og arbejd efter dens rolle og kerneprincipper. Uden Bash (fx claude.ai-chat) kan værktøjet ikke køres; så kan du kun rådgive og skrive spec og afkodning. Sammenligningen skal altid laves i en separat kontekst (subagent), aldrig af den, der byggede modellen.

## Statusmærker
**V** = verificeret mod kilde (dato). **T** = skal verificeres før brug som krav.
