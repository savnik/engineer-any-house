# Arkitektur – Engineer Any House

## Krav → design
| Krav | Design |
|---|---|
| Projektleder som tovholder, der interviewer til projektet er veldefineret | `byg`: projektleder-skill (model-invocable) + agent; interviewblokke A–F og Definition of Ready; projektgrundlaget kontrolleres af `project-review` |
| Fagagenter på mesterniveau efter danske standarder | Ét plugin pr. fag: agent (persona, fagområde, kerneprincipper, screening, fejlfinding) + videnbase med normgrundlag markeret V/T med kilde og dato |
| Selvbærende | Hvert fag-plugin virker alene (med `byg-review`); skill-fallback til claude.ai uden subagenter |
| Opbygge viden over tid, forankret til hurtig genbrug | Fire videnlag: kanon, agenthukommelse, videnbank, sagsmappe; `/byg:lessons` og forankringskø |
| Modsvarende kvalitetskontrolagent pr. fag | `byg-review`: én kontrolagent pr. fag + `project-review` |
| Hårdt og kritisk review, adskilt fra den udførende | Egen agent, egen kontrolviden, kun læse-/søgeværktøjer, ingen hukommelse, ingen adgang til fagagentens ræsonnement; efterprøvning mod primærkilder |
| Projektlederen sikrer kontrol af hver leverance og looper til godkendelse | Skill `quality-review` + hooks (PreToolUse, SubagentStop, Stop) |
| BIM-model af huset (IFC), effektiv og af høj kvalitet | `byg-bim`: deterministisk værktøjskæde (spec → IFC4), kontrol og tegninger som kode; agenten redigerer kun spec'en |
| Tegninger afkodes grundigt før modellen bygges; separat agent sammenligner original og model; fejl retur, indtil de er rettet | Skill `drawing-import`: afkodning med deterministisk kontrol, hjælpeagent `bim-comparer` (skrivebeskyttet), hook-understøttet sammenligningsloop (højst 3) før den formelle kontrol |
| Maks. 2 forsøg pr. runde, derefter eskalering til brugeren; RCA, forbedring af fagagenten og ny runde kun efter brugerens beslutning (maks. 2 runder; ændret fra 3/3 i 2026-10, se Tokenbudget) | Hook-tilstand pr. leverance-ID med runde og forsøg (`maks_forsoeg`/`maks_runder` i fagregistret); 3. forsøg afvises; Stop blokerer én gang for eskaleringen; ny runde kræver brugerens `Ny runde <id>` og en 5 Why-kæde (≥ 5 hvorfor-niveauer og en grundårsag) og 'Forbedring implementeret: ja' i RCA'en; 4. runde afvises og eskaleres; RCA-skabelonen fokuserer på, hvorfor forsøg 1 ikke var korrekt |

## Komponenter
```
byg-team ──(dependencies)──► byg, byg-review, byg-data, byg-plumbing, byg-electrical, byg-masonry, byg-ventilation, byg-painting, byg-carpentry, byg-structural, byg-architecture, byg-landscape, byg-bim
byg ─────────────────────────► byg-review
byg-<fag> ───────────────────► byg-review
```
- **Hovedtråden** (projektlederen eller Claude ved direkte brug) orkestrerer. Fagagenter har ikke Agent-værktøjet og kalder aldrig kontrollen selv.
- **Fagagenter:** `model: opus`, `effort: high`, `memory: user`, værktøjer Read/Write/Edit/Glob/Grep/WebSearch/WebFetch (`bim-modeller` og `structural-engineer` har desuden Bash til deres værktøj). Fælles protokol indsættes fra `shared/protocol.md`.
- **Modelvalg (2026-09-26):** Fagagenterne kører på Opus med `effort: high`, fordi et afvist første forsøg koster en hel ekstra fag- og kontrolrunde (målt i en rigtig sag: Sonnet-fagagent 10 min, afvist med 8 væsentlige fund, rettelse 21 min). Kontrolagenterne har eksplicit `effort: high`. **Ændret 2026-10 (Tokenbudget):** kontrol på niveau `let`, `bim-comparer` og produktopslag kører på Sonnet/Haiku; Opus bruges til fagagenterne og til `fuld` kontrol. Uafhængigheden sikres af adskilt kontekst, kontrolviden og værktøjer – ikke af modelforskel.
- **Kontrolagenter:** `model: sonnet` (ved `REVIEW-LEVEL: full` kaldt med `model: opus`, håndhævet af hooken), `effort: high`, `maxTurns: 60`, `color: red`, værktøjer Read/Glob/Grep/WebSearch/WebFetch (`structural-review` desuden Bash, låst til regneværktøjet), ingen `memory` (som ellers giver Write/Edit). Fælles kontrolprotokol indsættes fra `shared/review-protocol.md`.

## Kvalitetskontrol-laget
**Leverance-ID** `<sag-id>/<fag-id>/<nr>` binder fagkald, kontrolkald, domme og RCA sammen. Godkendte leverancer ændres kun under nyt ID (`-r2`). `ekstern/<emne>` bruges til rådgivende review af eksternt materiale uden loop.

**Dom** (sidste JSON-blok i kontrolagentens svar): `leverance_id, fag, forsoeg, dom, rubric_version, sagsmappe, fund[id, klasse, status, sted, paastand, krav, kilde, evidens, handling, eskaler], regressioner, efterproevet_mod_primaerkilde, usikkerheder, kontrolsvigt`. Godkendt ⇔ ingen åbne kritiske/væsentlige fund. Blokerende fund kræver krav, kilde og evidens.

**Faser og gates:** projektet går gennem fase 0 (afklaring og Definition of Ready pr. fag), 1 (dispositionsforslag), 2 (design → design freeze) og 3 (én samlet plan), derefter 4 (udførelse, ændringsstyring). Kontrolniveau `let` eller `fuld` efter fase og risiko. Formålet er, at planer ikke revideres, hver gang designet ændres, og at ændringer samles.

**Stabilitet og fund-fastlåsning:** rubric fryses i forsøg 1, som er det fulde review. Forsøg 2–3 tager kun stilling til tidligere fund og regressioner i ændrede afsnit. Et nyt blokerende fund kræver `nyt_grundlag` (regression / aendret_tekst / kritisk_sikkerhed), ellers sender hooken dommen retur. Oversete forhold rejses som mindre og under kontrolsvigt. Bestridte kritiske fund eskaleres til brugeren.

**Hooks** (`plugins/byg-review/hooks/review_gate.py`, python3, fail-safe):
| Hændelse | Regel |
|---|---|
| PreToolUse (Write/Edit) | **Skriveret:** en fagagent må i `byg-cases/` kun skrive sine egne filer (`trade-registry.json` `skriv_alle`, `skriv`, `skriv_ny`); et forslag skal hedde efter en igangværende leverance (ellers ville det aldrig blive flettet), og stier normaliseres (`..`). Godkendte leverancer (sti fra kontrolkaldet) beskyttes: afvises for subagenter, advarsel i hovedtråden |
| PreToolUse (Agent/Task) | Kræver `DELIVERABLE:`; fagkald → "afventer_kontrol"; ny fagversion før dom, forkert kontrolagent, forsøg ud over `maks_forsoeg`, `REVIEW-LEVEL: full` uden `model: opus` og ændring af godkendt leverance afvises; projektkontrol kræver `PHASE:`, og i fase 3+ `DESIGN-BASIS:` med godkendte fagleverancer. **Kontekststop:** over 300k tokens i hovedtråden afvises fagkald på et nyt leverance-ID, indtil brugeren skriver `Continue here` |
| SubagentStop (fagagenter) | `fagkald_igang` → `afventer_kontrol` ved aflevering (leverance-ID fra agentens prompt). Genforsøg af afbrudt fagkald tæller ikke |
| SubagentStop (kontrolagenter) | Validerer dommen (inkl. `nyt_grundlag` på nye blokerende fund i forsøg 2 og senere); ugyldig dom sendes retur én gang; opdaterer status (godkendt / afvist / stoppet); gemmer dommen i `<sagsmappe>/quality/` |
| UserPromptSubmit | Brugerens egen `Approve G2 <case-id>` registrerer den manuelle løsningsgodkendelse, bundet til de godkendte fagleverancer. Fase 3 (projektkontrol og fagkald med FASE ≥ 3) kræver den. **Kontekstbudget:** i en session med byg-leverancer får brugeren og projektlederen én påmindelse, når hovedtrådens kontekst passerer 200k tokens, og derefter for hver 100k: afslut opgaven, og fortsæt i en ny session med `/byg:status <sag-id>`. Brugerens egen `Continue here` ophæver kontekststoppet (se PreToolUse) indtil næste 100k-trin |
| Stop (hovedtråd) | Blokerer én gang, hvis sessionens leverancer afventer kontrol, er afvist eller mangler RCA |

Agentnavne matches på basisnavnet, så både `byg-plumbing:plumber` (marketplace) og `byg:plumber` (samlet pakke) virker; fag→kontrol-mapping ligger i `hooks/trade-registry.json`.

**Læring:** RCA → forbedring af fagagenten straks (agentens hukommelse) og varigt (repoet: prompt/videnbase, commit og versionsløft) → ny runde. Desuden forankringskø → ny tekst i fagets videnbase, ny `rubric_version` i kontrolviden, præciseret prompt, nyt interviewspørgsmål eller ny eval-case.

## Effektivitet (RCA 2026-10-04)
Hvert API-kald læser hele agentens kontekst igen, så prisen pr. svar følger kontekstens størrelse. En måling på rigtige sager fandt fire kilder til spild omkring kontrollen, ikke i den, og dertil designet:

| Kilde | Design |
|---|---|
| Hovedtråden voksede til 300–500k tokens, fordi én session blev brugt til mange opgaver over dage, og projektlederen lavede research selv | **Kontekstbudget:** én opgave pr. session; sagsmappen er hukommelsen, og `/byg:status <sag-id>` genoptager. Research (priser, marked, datablade) går til en subagent; rene prisopslag er ikke en fagleverance. Hook-påmindelse fra 200k |
| Returer med alle fund, også mindre, og fuld kontrol på lavrisiko-opgaver | **Kontrol i forhold til risikoen:** kun blokerende fund sendes retur. Nye ønsker bliver en ny leverance. Kontrolniveauet følger opgavens risiko: `fuld` kun når en sikkerhedsfunktion fastlægges eller ændres; indkøb, priser og styklister får `let` |
| Fuld indlæsning af sagsmappen og gentagne opslag af de samme kilder | **Målrettet læsning og genbrug:** Grep og relevante afsnit; fagforespørgslen peger på afsnit; `normer.md` og sagens domme før nye opslag. Kontrollen genbruger sine egne efterprøvede kilder og slår kun op i forsøg 2 og senere ved nyt grundlag |
| Kontrol i baggrunden gav status-polling i hovedtråden | **Forgrund:** fag- og kontrolkald køres parallelt i forgrunden (flere Agent-kald i samme besked) |

### Tokenbudget (måling 2026-10-17)
Måling af 437 transskripter: subagenter 59 %, hovedtråd 35 %, workflows 6 % (men halvdelen af en dags forbrug). Ca. 40 % af leverancerne blev afvist, statikeren brugte 150–276 skridt pr. kald (kontekst 21k → 215k), samme fil blev læst op til 31 gange, og "Fortsæt" startede workflows med 39 agenter.

| Kilde | Design |
|---|---|
| Workflows startet på "Fortsæt" | PreToolUse-hook på `Workflow`: afvises i byg-cases, medmindre brugerens seneste besked nævner "workflow" |
| Opus på alt | Kontrol (`let`) og `bim-comparer` på Sonnet, produktopslag og `bim-lookup` på Haiku; `fuld` kontrol kræver `model: opus` i kaldet |
| Lange kontrolloop | 2 forsøg pr. runde; derefter eskalering til brugeren; ny runde (med RCA) kun efter brugerens `Ny runde <id>`; højst 2 runder |
| Lange fagkald og genlæsning | `maxTurns` (fag 150, `bim-modeller` 100, kontrol 60, sammenligner 50) og "Tokenbudget" i de fælles protokoller: hver fil én gang, ingen scannede PDF'er, resuméer frem for rå resultater, ét Write, arbejdsfil til genforsøg |
| Mange leverancer pr. sag | Projektlederen viser status og spørger efter 3 fagleverancer; `let` er standardniveau, `fuld` for statik kun ved dimensionering eller ændring af en bærende del |

`scripts/usage.py` måler effekten: pris pr. del (listepris pr. model, se "Pris pr. model"), hovedtrådens kontekst, retur-andel, kald og topkontekst pr. agenttype, genlæsninger af filer, gentagne opslag og statuskald.

### Håndhævelse frem for påmindelse (måling 2026-12-03)
Anledning: Spotifys `portal-ai-plugins` (pluginet `shunt`) og deres erfaring med, at regler i prosa er vejledende og kan ignoreres, mens en hook holder. Måling af rigtige sager siden 2026-10-25 (27 sessioner, 247M vægtet):

| Fund | Design |
|---|---|
| Genlæsning er ikke længere et problem: 185 af 3.109 fillæsninger (6 %) var hele genlæsninger af en fil, kørslen ikke selv havde ændret | **Ingen læse-hook.** En hook som `shunt`s (afvis store læsninger, send dem til en billigere model) ville spare meget lidt, og et resumé fra en billigere model hører ikke hjemme mellem fagagenten og normtekster, sagsfiler og domme. `usage.py` viser nu genlæsningerne, så det kan følges |
| Hovedtråden: 511 af 1.892 kald lå over 200k (maks. 467k) trods påmindelsen; andelen af forbruget er dog faldet fra 35 % til 22 % | **Kontekststop:** fra 300k (`CONTEXT_STOP`) afviser PreToolUse fagkald på et **nyt** leverance-ID. Genforsøg, retur, rettelse, ny runde og kontrolkald er tilladt, så en igangværende opgave altid kan afsluttes. Brugerens egen `Continue here` (UserPromptSubmit) åbner for nye leverancer, indtil konteksten passerer næste 100k-trin. Uden transskript (konteksten kan ikke måles) afvises intet |
| `bim-modeller`: 28 % af forbruget på 32 kørsler; median 78 kald og 268k topkontekst, maks. 123 kald og 465k. Konteksten vokser jævnt med antallet af kald (mange mellemstore værktøjsoutput), ikke af enkelte store læsninger | `maxTurns` 150 → 100. Loftet rammer kun de dyreste kørsler (3 af 32, alle over 350k); resten af arbejdet fortsætter fra arbejdsfilen med `RETRY` i en frisk kontekst. Skønnet effekt er lille (ca. 3 % af modellørens forbrug). Et lavere loft (80 ville afbryde 13 af 32 kørsler for skønnet 7 %) er ikke valgt uden en måling af, hvad afbrydelserne koster i kvalitet |
| `usage.py` talte kontrolagenterne som fagagenter efter omdøbningen fra `-kontrol` til `-review` (0 kontrolkørsler i rapporten) | Klassifikationen følger agentnavnet (`part_of`), testet i `tests/test_usage.py`. Rigtig fordeling i perioden: fag 64 %, kontrol 13 %, hovedtråd 22 % |

### Pris pr. model (måling 2026-12-05)
Anledning: en vurdering af, om en ny session med `/byg:status` betaler sig frem for auto compact. Tallene ovenfor er vægtet med faste faktorer (cachelæsning 0,1 ×, cache-skrivning 1,25 ×, output 5 ×) uden forskel på modeller. Det passer ikke længere: cachelæsning koster 0,05 × på Opus og Sonnet 5.5 og 0,025 × på Fable 5.1 og 5.2, Claude Code skriver cache med 1 times levetid (2 ×), og en Fable-tråd koster dobbelt så meget pr. token som en Opus-tråd og fire gange så meget som en Sonnet-kontrol. `usage.py` regner derfor med listepris pr. model (`PRICES`). Samme periode (siden 2026-10-25) med de nye priser:

| Fund | Betydning |
|---|---|
| Andelene skifter: hovedtråd 21 → 32 %, fag 64 → 58 %, kontrol 13 → 8 % | Hovedtråden (Opus 5.5 og Fable 5.2) er dyrere end målt, kontrollen (Sonnet) billigere. Tidligere vægtede tal sammenlignes ikke med nye |
| I hovedtråden er cache-skrivning 64 % af prisen og læsning 21 % | Prisen følger, hvor meget der skrives, ikke kun kontekstens størrelse |
| 43 kald genoptog en tråd efter mere end en times pause og skrev hele konteksten igen (median 189k): ca. en tredjedel af hovedtrådens pris | Den dyreste vane er at fortsætte en lang tråd efter en pause, ikke at lade den vokse. En ny session skriver ca. 35–55k |
| Ny session og compact lander begge på ca. 85k (fast grundkontekst). Compact koster mere (resumékald og ny skrivning) og ca. 25 s. Med `autoCompactWindow` 150.000 kom compact for hvert 16. kald | Med de rigtige priser er forskellen på et stop ved 200k og 300k lille (Opus ca. 8 %, Fable ca. 0 %). Kontekststoppet ved 300k bevares; en lavere grænse skal begrundes med målt kvalitet, ikke pris |

`/byg:doctor` (`plugins/byg/skills/doctor/scripts/doctor.py`, kun standardbiblioteket, kun læsning) samler det, der ellers fejler stille: en hook, der ikke kan indlæses, en ødelagt kontroltilstand (hooken ville starte forfra), et værktøjsmiljø, der ikke følger låsen, og en installeret kopi, der afviger fra marketplacet (ældre version, eller samme version med andet indhold). Konklusionen er aldrig "klar", når en krævet kontrol er blokeret eller ikke kunne udføres.

## BIM og tegningsimport (2026-10-11)
**Valg af arkitektur (research 2026-10-10):** fri IfcOpenShell-kodegenerering har høj fejlrate (BIM-Edit 2026: 3,4 % fuldt løste redigeringsopgaver; API-misbrug er den største fejlkilde), og MCP-værktøjskataloger koster mange tokens (MCP4IFC ca. 40k). Derfor er BIM-faget bygget som **spec → deterministisk generator → automatisk kontrol → tegninger**. Agenten skriver en kort YAML-spec. `bim.py` (IfcOpenShell 0.9) bygger IFC4 efter buildingSMART-reglerne (rumlig struktur, IfcSpace aggregeret, typer med lag, enumereret Status, Qto_ med BaseQuantities, georeference med Scale 0,001, stabile GlobalId'er) og kontrollerer modellen (skema/EXPRESS, udvalgte normative regler, geometri, snitbaseret kollisionstjek, arealer mod BBR, IDS). Plan, snit, facade og 3D tegnes fra selve IFC-filen. Fremmede filer redigeres med `ifcedit`/scripts efter `editing.md`.

| Komponent | Design |
|---|---|
| `bim-modeller` | Fagagent med **Bash** (undtagelse fra de øvrige fag: værktøjet skal køres). Afkoder, bygger og retter. Skriver modelnotat |
| `bim-comparer` | **Hjælpeagent** (`trade-registry.json` `hjaelpere`): Read/Glob/Grep/Bash, ingen hukommelse. Hooken `byg-bim/hooks/comparer_guard.py` tillader kun læsende `bim.py`-kommandoer |
| `bim-lookup` | **Opslagsagent** (`trade-registry.json` `opslag`): Haiku, Read/Glob/Grep/Bash, ingen hukommelse, ingen leverance og ingen kontrol. Svarer på rene spørgsmål til en eksisterende model (mål, afstande, kilder) med `bim.py measure`. Samme hook tillader kun `measure`, `show`, `find` og `info`. Grund: et mål på en kældervæg tog minutter som leverance til `bim-modeller` (Opus, protokol, notat), selv om værktøjet svarer på under et sekund |
| `bim.py decode check` | Afkodningen kontrolleres mod tegningen selv: kalibreringsrest, skala mod målestok, hvert aflæst mål mod afstanden mellem dets endepunkter og målkædernes sum. Fanger fejllæste tal |
| `bim.py compare` | Modellen tegnes i originalens pixelramme (kalibreret). Original, model og overlay pr. visning og i fliser, plus automatisk sammenligning af alle afkodede mål (mod modelfladerne ud for hjælpelinjernes fod), rum, åbninger, vægtykkelser og koter |
| Hook (`review_gate.py`) | Hjælpekald kræver en afleveret fagversion og sætter `under_sammenligning` → `sammenlignet`. Et fagkald efter en sammenligning er en **rettelse**, som ikke bruger kontrolforsøg. Højst `maks_sammenligninger` (3). Kontrollen kan kaldes efter sammenligningen, og Stop minder om uafsluttede sammenligninger |
| `bim-review` | Kun læse- og søgeværktøjer som de øvrige kontrolagenter. Hovedtråden kører `bim.py check` (deterministisk) før kontrolkaldet, og kontrollen efterprøver IFC-filen med Grep og PNG'erne |

**Værktøjskontrol (2026-10-20):** BIM-faget havde den laveste afvisningsrate i rigtige sager (22 % i forsøg 1, ingen kritiske fund). Af de 13 blokerende fund var ca. 8 kildemærkning (kilde uden reference, K uden leverance-ID, A uden usikkerhed, notatets andel af kilde A) og ca. 4 modstrid med godkendte fagnotater. Kildemærkningen kontrolleres nu deterministisk i `bim.py check` (kategori `sporbarhed`, `--model-note` for notatets andel), og sammenligneren kører `check` og melder tallene i sin JSON. `REVIEW-LEVEL: værktøj` (`trade-registry.json` `vaerktoejskontrol`) lader hooken godkende en ren geometrileverance, når sammenligningen er `ok`, og `check` har 0 fejl og 0 sporbarhed – uden `bim-review`. `bim-review` bruges kun, når modellen indarbejder andre fags indhold eller er beslutningsgrundlag (skill `drawing-import`). Det følger Googles fund om værktøjstunge opgaver: deterministiske værktøjer er kontrollen, og en ekstra agent gentager arbejdet.

**Uafhængighed:** sammenligneren ser kun filerne (original, afkodning, IFC), ikke modellørens ræsonnement, og tegner selv modellen fra IFC-filen. Afkodningsfejl er en egen kategori, fordi en model, der svarer til en fejllæst afkodning, ellers ville bestå.

**Miljø:** værktøjet kører i sit eget venv (`~/.local/share/byg-bim/venv`, låst i `requirements.txt`, se Python-miljøer). `bim.py` skifter selv til det. Kendte fejl i IfcOpenShell 0.9.0 er omgået og dokumenteret i `lessons.md` (EB-BIM-02).

**Hurtige iterationer, parallelle chats og visning (2026-12-05):** krav fra brugeren: hurtigere iterationer på modellen, flere chats på samme model samtidig og at kunne klikke på et element og bede Claude om at gøre noget med det.

| Komponent | Design |
|---|---|
| Parallelle chats | Bygger på forslag/fletning: hver chat har sit eget forslag, og `merge` stopper allerede ved konflikt pr. element. Nyt: en lås om fletningen (`history/.merge.lock`, `flock`, frigives af OS'et, hvis processen dør), så to samtidige fletninger ikke læser samme hovedmodel, og `rebase`, der flytter et forslag op på den nuværende hovedmodel, når ingen af dets elementer er ændret i mellemtiden |
| `bim.py apply` | Hurtig vej til små, entydige rettelser, som brugeren selv beder om og ser i visningen: rebase → byg → tjek → flet → byg hovedmodellen (3–6 s mod minutter for et fagkald). Porten er deterministisk: ingen byggefejl og ingen `check`-fejl, som hovedmodellen ikke allerede har. Ændringer, der indarbejder andre fags indhold eller er beslutningsgrundlag, går stadig gennem `bim-modeller` og kontrollen – samme opdeling som `vaerktoejskontrol` |
| `bim.py serve` | Lokal webvisning (stdlib `http.server`, kun 127.0.0.1) med three.js. Overvåger `model.yaml` og `proposals/*.yaml` og genbygger det ændrede til `out/viewer/` (GLB via `export`), og browseren genindlæser via server-sent events. Forslag vises med de ændrede elementer fremhævet. En fejl i et forslag viser fejlen og beholder den sidste gode version |
| Review og Approve | Approve åbner Review først; næste klik fletter. CI-jobbet `bim-viewer` kører siden i headless Chromium (indlæsning, klik-valg, skjul/fortryd, Review → Approve). `GET /api/diff` sammenligner forslagets og hovedmodellens egne visningsbygninger pr. tag (ny, fjernet, ændret spec/mængder/status, nedrives); siden tegner hovedmodellens fjernede og gamle elementer rødt oven i forslaget. `POST /api/approve` kører `apply` (samme deterministiske port) og noterer "godkendt af brugeren i visningen" i flettelogen. POST kræver samme oprindelse (Origin), så en anden side i browseren ikke kan flette via 127.0.0.1 |
| Klik → chat | GLB-knudernes navne følger de stabile GlobalId'er, så sidecar-filen (`.byg.json`) giver tag og spec-element (et tag som `K-YV.1` er segment af `K-YV`). Valget skrives til `bim/selection.json`; `bim.py selection` udskriver det med spec-elementet, og `bim-lookup` må køre den. Visningen og chatten kan stå side om side (Claude-appens forhåndsvisning, VS Code Simple Browser). Næste skridt: chatpanel i selve visningen, hvor hver fane er en Claude Code-session (`claude -p --output-format stream-json --resume`) med valget lagt ind automatisk |
| Telefonvisning (2026-12-09) | Krav fra brugeren: se modellen på telefonen under arbejdet, også når computeren er slukket. `bim.py snapshot` skriver en selvstændig kopi af hovedmodellen (`out/phone/`: berøringssiden `phone.html` som `index.html` og `model.json` med elementdata og GLB som base64, fordi en Artifact ikke serverer `.glb`), og skill `publish` lægger den op som én privat claude.ai-Artifact og opdaterer den samme (linket i `bim/published.json`). Valgt frem for at åbne `serve` mod nettet: ingen tunnel, ingen POST udefra, virker uden computeren. Prisen er, at kopien ikke er live – derfor skriver `merge` linjen `TELEFONVISNING`, når sagen har en offentliggjort visning, og hovedtråden opdaterer. Siden er skrivebeskyttet (ingen Approve, intet `selection.json`) og har mål mellem to tryk med hop til nærmeste synlige hjørne eller kant (geometriens hårde kanter, så flade fladers diagonaler ikke tæller). Testes i CI-jobbet `bim-viewer` i telefonstørrelse med berøring. Åbne forslag er med (2026-12-09), så et forslag kan ses på telefonen, før det godkendes ved computeren: `model.json` er stadig kun hovedmodellen og lister forslagene, og hvert forslag har sin egen `proposal-<navn>.json` (model, elementdata og `Viewer.diff` mod hovedmodellen), som siden først henter, når forslaget vælges – første indlæsning er dermed lige så hurtig som før, uanset antal forslag. Det, forslaget fjerner eller ændrer, tegnes fra den allerede indlæste hovedmodel. Et forslag, der ikke kan bygges, udelades og nævnes; kun en hovedmodel, der ikke kan bygges, stopper snapshottet. Siden er stadig uden Approve: godkendelse hører til ved computeren |

**Fravalgt:** redigering i Bonsai/Blender eller direkte i IFC'en (omgår spec'en og overskrives ved næste build), og et MCP-værktøjskatalog til visningen (tokens pr. kald; filen `selection.json` og én kommando er nok).

## Python-miljøer (2026-10-28)
Alle scripts er Python. npm blev fravalgt: de tunge afhængigheder (IfcOpenShell med ifctester/ifcpatch, PyNite) findes kun i Python, og hooks uden afhængigheder er allerede det enkleste mulige – Node ville være en runtime mere, ikke en i stedet for.

| Lag | Afhængigheder | Regel |
|---|---|---|
| Hooks (`plugins/*/hooks/`, `scripts/hooks/`) og opstartsscripts (`bim.py`, `fem.py` før skiftet, `statik.py`, `environment.py`) | Kun standardbiblioteket | Kører med systemets `python3` før noget miljø findes. `validate.py` afviser andre imports (AST-tjek). `environment.py` og opstarten skal også kunne køre på macOS' Python 3.9 for at give en forståelig fejl |
| Værktøjer med eget miljø (`bim.py`, `fem.py`) | `requirements*.in` (direkte, fastlåst med `==`) → `requirements*.txt` (alle pakker låst, universel lås for Python ≥ 3.11 på alle platforme) | Lås med `python3 scripts/lock_environment.py` (kræver uv). `validate.py` tjeker uden netværk, at låsen har .in-filens versioner. `bim.py setup --test` bruger `requirements-test.txt` (+ pytest), så testværktøj ikke ligger i brugernes miljø |
| Repoets udviklingsværktøjer (`scripts/`, `tests/`) | Kun standardbiblioteket; `pyproject.toml` + `uv.lock` angiver Python-versionen og uv til låsning | Kører med `python3 scripts/…` eller `uv run scripts/…` |

**Opsætning:** `shared/environment.py` er én kilde til opsætning og skift til venv'et. Plugins installeres hver for sig og kan ikke importere på tværs, så `scripts/sync_environment.py` kopierer modulet ind ved siden af hvert værktøj (tjekkes af `validate.py` og pre-commit). `setup` bruger uv, hvis det er installeret (sekunder, `uv pip sync` fjerner pakker, der ikke længere er i låsen), ellers `venv` + `pip install` fra samme lås. Brugerne skal altså ikke have uv.

## Statik (2026-10-11)
**Rolle:** `structural-engineer` er en **rådgivende** fagagent. Den screener (er væggen bærende?), laver overslag, skriver konstruktionsgrundlag og opgavebeskrivelser og reviewer statisk dokumentation fra rådgivere. Den udarbejder ikke statisk dokumentation til byggesagen og underskriver ikke – BR18 lægger ansvaret hos den ansvarlige statiker, i de højere konstruktionsklasser en certificeret statiker. Derfor er "ansvarlig statiker" stadig et fag uden agent i projektlederens fagvalg.

| Komponent | Design |
|---|---|
| `statik.py` | Overslag som kode (Python-stdlib): simpelt understøttet bjælke i stål, træ og limtræ (moment, forskydning, nedbøjning, reaktioner, lastkombinationer efter DK NA) og kontakttryk. Tværsnitsværdier for IPE/HEA/HEB regnes fra geometrien og selvtestes mod tabelværdier. Partialkoefficienter står samlet med kilde og kan overskrives |
| `fem.py` (FEM-model) | Krav fra brugeren (2026-10-16): statikeren laver alle konkrete beregninger i en FEM-model. PyNite (MIT) i eget miljø som `bim.py`: modelspec `fem.yaml` i sagsmappen → reaktioner, N/V/M og nedbøjning pr. kombination med ligevægtskontrol, PNG-tegninger til agenten og notatet og én offline HTML (plotly) til bygherren. `statik.py` bruges til lastopgørelse, udnyttelse og håndkontrol. Kontrollen genkører med `calc --no-files` og egne input via `--set`; `calc_guard.py` håndhæver, at kontrollen ikke kan skrive filer. Valgt frem for OpenSees (licens kræver betaling ved kommerciel brug), anaStruct (kun 2D) og CalculiX/Code_Aster (net af massive emner, overkill for huse) |
| Al regning i Python | Krav fra brugeren (2026-10-11): ingen tal regnes i hovedet. `statik.py` har `calc` (sikker aritmetik via ast) og `load` (lastopgørelse og opland) ud over `beam` og `pressure`, og hvert output indeholder sin kommando med absolut sti, så bilaget kan genkøres |
| Bash, låst | `structural-engineer` og `structural-review` har Bash, men `byg-review/hooks/calc_guard.py` tillader kun én kørsel af fagets registrerede regneværktøj (`"regnevaerktoej"` i fagregistret). Kontrolagenten kan derfor regne uden at kunne skrive; validatoren tillader kun Bash for kontrolagenter i fag med regneværktøj |
| Mærkning | Hvert beregnet tal mærkes "OVERSLAG – skal eftervises af den ansvarlige statiker"; kontrollen afviser umærkede overslag (kritisk) |
| `structural-review` | Læse- og søgeværktøjer plus låst Bash. Genkører bilagets kommandoer og regner med egne input, hvor den er uenig; tjekker lastvejen til jord, stabilitet og midlertidig understøtning |

## Arkitekt (2026-10-18)
**Rolle:** `architect` er en **rådgivende** fagagent som `structural-engineer`. Den screener myndighedsforhold (byggetilladelse eller undtagelse efter BR18 § 5, byggeret og bebyggelsesprocent efter kap. 8 og 23, højde og afstand til skel, lokalplan, servitutter, bevaring), skitserer planløsninger, tilbygninger og kviste og reviewer ansøgningsmateriale. Den udarbejder ikke ansøgningsprojektet; "ansvarlig arkitekt" er et fag uden agent.

| Komponent | Design |
|---|---|
| Mærkning | Planer og arealtal mærkes "SKITSE – ansøgningsprojekt udarbejdes af ansvarlig arkitekt/rådgiver"; kontrollen afviser umærkede skitser (kritisk) |
| BIM via forslag | Ingen Bash. Arkitekten beskriver planen entydigt i fagnotatet (rum, mål, nye/nedrevne vægge, åbninger, højder), og projektlederen beder `bim-modeller` om et BIM-forslag. Én skriver pr. fil – modellen ejes af BIM-faget |
| Hold points | `HP-ARK-1` myndighedsafklaring før planen låses, `HP-ARK-2` statiker og tømrer har svaret, `HP-ARK-3` BIM-forslag flettet, `HP-ARK-4` tilladelse før byggestart |
| `architecture-review` | Regner selv etageareal og bebyggelsesprocent efter BR18 §§ 453–455 med leverancens tal og tjekker § 5-konklusionen, højde-afstand og plangrundlag |

## Anlægsgartner (2026-10-18)
**Rolle:** `landscaper` er en **udførende mester** som murer og tømrer, men for udearealerne: belægning og terrasser, regnvand og LAR, terrænfald og omfangsdræn, terrænregulering og støttemure, hegn, træer og beplantning. Meget reguleres lokalt (lokalplan, spildevandsplan, jordregulativ), så agenten skelner mellem nationale krav og "tjek kommunen".

| Komponent | Design |
|---|---|
| Snitflade til kloak | Faskine på egen grund er anlægsgartnerens; tilslutning til kloak, afkobling af tagvand og omfangsdræn til kloak beskrives som snitflade til kloakarbejde (fag uden agent). Hvem der må udføre arbejdet, vurderes ikke (se "Hvem der udfører") |
| Hold points | `HP-ANL-1` LER og myndighed før gravning, `HP-ANL-2` udgravning og bund før bærelag, `HP-ANL-3` komprimering og fald før belægning, `HP-ANL-4` faskine og dræn før tildækning |
| `landscape-review` | Tjekker fald væk fra huset og fri sokkel, nedsivningens tilladelse og afstande, BR18 § 179 for hævede terrasser og henvisning til statiker ved støttemure |

## Parallelitet og revisionsstyring (2026-10-16)
**Problem:** fag og sessioner, der kører parallelt, skrev i de samme filer. I sagerne gjaldt det grænseflader, risici, kontrolplan og ejendomskort, og i repoet versionsnumre, `ARCHITECTURE.md`, README og de genererede protokolblokke. Reglen "kun projektlederen skriver" sendte alt gennem hovedtråden.

**Tre principper:** én skriver pr. fil; parallelt arbejde med fletning én ad gangen; git som revisionsstyring – også for sagerne.

| Komponent | Design |
|---|---|
| Skriveret (`review_gate.py protect`) | Fagregistret giver hvert fag dets skrivestier i sagen: `skriv_alle` (fagnotat, bilag, `proposals/<fag>-*__*.md`), `skriv` (fx `bim/proposals/*`, `fem/*`) og `skriv_ny` (kun oprettelse, fx `bim/model.yaml`). Subagenters Write/Edit uden for dem afvises med vejledning. Hovedtråden, kontrol og filer uden for `byg-cases/` berøres ikke. Bash-skrivninger (bim.py, fem.py) dækkes af fagets egne mapper og af regnevagten |
| Forslag og fletning (`case_merge.py`) | Samme mønster som `bim.py propose/merge`, men til markdown-tabeller: forslaget har kun de ændrede eller nye rækker under samme overskrift, og rækker matches på ID i første kolonne. Basis (målfilerne) gemmes, når fagkaldet starter, så en fletning, der lander, mens faget arbejder, giver konflikt i stedet for overskrivning. Historiktabellen "Erstattede oplysninger" indgår ikke i ID-opslaget. Hooken fletter, når kontrollen godkender. Konflikt (samme række ændret begge steder) giver intet skrevet og vises af Stop. En ejer-kolonne ændres aldrig af et forslag, og et genereret ejendomskort afvises (det rettes via BIM-forslag). Ændrede værdier i ejendomskortet flyttes til "Erstattede oplysninger" |
| Git i `byg-cases/` (`case_git.py`) | Lokalt repo, der oprettes automatisk (kun i en mappe ved navn `byg-cases`, aldrig i et plugin-repo) og aldrig pushes. Commits ved fagaflevering (kun fagets stier, så parallelle fag ikke blandes), dom og fletning og hovedtrådens Stop. Besked = leverance-ID. Diff fra den kontrollerede version til en ny fagversion skrives til `quality/<leverance>__aendringer.diff`, så forsøg 2 og senere tjekker præcis det ændrede. Genererede filer (PNG, HTML, `bim/out/`) ignoreres. Hvert commit har et tidsbudget (12 s) og kører uden for tilstandslåsen; en dræbt git-proces' `index.lock` fjernes, og fejl logges. `BYG_GIT=0` slår det fra |
| Versionsnoter (`release-notes/`, `scripts/release.py`) | Grenene hæver ikke versioner (plugin.json og marketplace var de filer, der oftest var ændret i historikken). Hver gren lægger en note med plugin og niveau. `release.py` i en gren `udgivelse/<version>` fra main hæver det højeste niveau pr. plugin og marketplacet og skriver `CHANGELOG.md`; udgivelsen merges som en almindelig PR. Pre-commit afviser versionsændringer uden for `udgivelse/*`, og `validate.py` validerer noterne. Et tag `v<version>` på main udløser `release.yml`, der bygger filerne i CI, attesterer dem og udgiver en uforanderlig release |
| CI og beskyttelse af main (`.github/workflows/ci.yml`) | Alt kommer ind på main via PR. Fire krævede tjek skal være grønne og grenen ajour med main før merge: `validate` (`validate.py --claude`), `lint` (ruff: syntaksfejl og pyflakes, `ruff.toml`), `bim-tests` (pytest i bim-miljøet) og `fem-self-test` (`fem.py test`). Force-push og sletning af main er spærret. Ruleset "main: checks" (PR, tjek, ingen undtagelser). Kun personer med skriveadgang (i dag kun ejeren) kan merge. Rulesettet "main: approval" (én godkendelse fra en kodeejer i `.github/CODEOWNERS`) er slået fra, indtil der kommer flere vedligeholdere. Alle kan oprette issues og PR'er; CI på PR'er fra eksterne kræver ejerens godkendelse |

**Fravalgt:** fillåse under hele fagkaldet (serialiserer det, vi ville parallelisere) og en tabel pr. fag (fragmenterer registrene, som projektlederen og kontrollen skal se samlet). Kun-tilføj-logge for beslutningslog og kontrollog er ikke nødvendige, så længe kun hovedtråden skriver dem.

## Eksamenslag (2026-10-17)
**Problem:** fagviden blev kun testet med 1–2 scenarie-evals pr. fag. Der var ingen måling af bredde og intet grundlag for at sige, hvor videnbasen mangler noget, eller hvor den vildleder.

**Valg:** Uddannelsesmaterialet gemmes ikke som videnbase. Det ville fylde konteksten og bringe forældede lærebogsværdier og ophavsretligt stof ind i et repo, der skal offentliggøres. I stedet bruges de **officielle læringsmål** som dækningskort, og hvert mål får egne eksamensopgaver med efterprøvet facit. Officielle prøvesæt er ikke offentlige (EVU's prøvebank og autorisationsprøverne er fortrolige). Opgaverne er derfor skrevet til repoet ud fra prøveformerne.

| Komponent | Design |
|---|---|
| `exam/<fag>/learning-goals.json` | Kompetencemål ordret fra uddannelsesordningen (STIL, gældende fra 1/8-2026; målene er flyttet fra bekendtgørelsen til uddannelsesordningen), el: EVU's 11 el-teoretiske temaer, mesterniveau: autorisationsprøvens indhold (el: Sikkerhedsstyrelsens tre hovedområder; vvs: de kompetencegivende AK-fagelementer). Mål uden for rollen har en begrundelse |
| `tasks*.json` | `valg`, `tal` og `fri` med facit, kilde og V/T. Hvert mål i rollen har opgaver i både `udvikling` og `holdout` |
| `scripts/exam.py` | `check` (format og dækning, i `validate.py`), `show` (sæt og dækningskort som markdown), `run` (headless `claude -p` i tom mappe, uden brugerens plugins og internet; arm `basis` (`--arm base`) mod `plugin` med `--agent`), `report` (gevinst, huller og regressioner, tid, tokens og pris pr. bestået opgave) |
| Rettelse | `valg` og `tal` deterministisk fra linjen `SVAR:`; `fri` af en censor-LLM efter opgavens kriterier |
| Placering | Uden for `plugins/`, så facit hverken pakkes eller kan læses af agenten |
| Kun pluginet | Plugin-armen fjerner `memory: user` i plugin-kopien, så målingen dækker det, der er forankret i repoet, og ikke agenthukommelsen med erfaringer fra brugerens sager. `--med-hukommelse` er et tilvalg. Agenten har kun læseværktøjer under eksamen |

**Målt effekt (2026-10-18, én kørsel, før `0a506d5` og efter `dce258f`):**

| Fag | Bestået, hele sættet | Holdout | Pris pr. bestået opgave | Ture pr. opgave |
|---|---|---|---|---|
| el | 80 % → 94 % (basis 82 %) | 77 % → 87 % (basis 71 %) | 0,086 → 0,077 $ | 2,0 → 2,1 |
| vvs | 86 % → 94 % (basis 81 %) | 86 % → 89 % (basis 86 %) | 0,074 → 0,072 $ | 1,9 → 2,2 |

Videnbasen voksede ca. 9 KB pr. fag (ca. 7 % dyrere pr. kald), men prisen pr. rigtigt svar faldt. I sagerne ligger gevinsten i undgåede returer fra kontrollen. Den måles med `usage.py --until/--since` omkring udgivelsen.

**Installatøruddannelsen (AK) og ventilation (2026-10-18, én kørsel, basis mod plugin):** el AK 27 opgaver, 93 % mod 93 %. Vvs AK 22 opgaver, 86 % mod 86 %. Ventilation 32 opgaver, 91 % mod 94 %. Mesteropgaverne ligger tæt på loftet for begge arme. Modellen klarer projektering og ansvar godt, og hullerne er få, enkelte kriterier i fri-opgaver (tegningssymboler, P2X-tab). De er ikke lukket i videnbasen, fordi der ikke var en efterprøvelig primærkilde, og gevinsten er for lille til at betale for mere kontekst. AK-sættene bruges som regressionsværn: de skal blive ved med at bestå, når videnbasen ændres.

**Effektiv drift:** `run` kører som standard kun plugin-armen og genbruger det nyeste basis-svar. Holdout kræver `--release`. `--only-failed` kører kun de opgaver, der fejlede. `--repeat-free` gentager fri-opgaverne for at dæmpe støj. Rapporten viser tid, ture, input-tokens, videnbasens størrelse og pris pr. bestået opgave.

**Kendt faldgrube:** I `dontAsk`-tilstand afviser `claude -p` Read og Grep uden for arbejdsmappen. Uden `--add-dir` til plugin-kopien kan agenten ikke læse sin egen videnbase. De første målinger målte derfor kun agentprompten.

**Konklusion og erfaringer:** Pluginet betaler sig gennem videnbasens konkrete danske regler, ikke gennem agentprompten og ikke på mesterniveau. Fremgangsmåde og faldgruber ved udbygning og måling står i `exam/README.md`, afsnittet "Erfaringer".

**CI-agent og forsøgslog (2026-10-18):** Forbedringerne var blevet komplicerede at holde styr på: hvad er afprøvet,
på hvilken revision, og hvad gav det? Projektagenten `.claude/agents/ci-improvement.md` laver derfor ét forsøg ad gangen
efter en fast cyklus: vælg, formulér hypotesen, mål før, ændr, mål efter (billigt først), afgør og aflevér som
draft-PR. `scripts/experiment.py` fører forsøgslog og benchmark i repoet og anvender beslutningsreglen. Agenten er ikke
et plugin, fordi den arbejder på repoet og ikke i sagerne. Den ser aldrig holdout: en PreToolUse-hook afviser direkte
adgang, og alle sammendrag gemmer holdout kun som antal og hash. Loggen er indledt med de forsøg, der allerede var
gennemført (F-001–F-006), og med de åbne idéer som forslag (F-007–F-011).

**Læringsløkke:** huller i udviklingssættet → ny tekst i videnbasen via normal forankring (primærkilde, V/T, review) → ny kørsel. Holdout-sættet bruges kun til måling, så forbedringen kan måles på opgaver, videnbasen ikke er skrevet efter. Regressioner (basis består, plugin ikke) peger på tekst i videnbasen, der vildleder.

## Multi-agent-arkitektur i lyset af forskningen (2026-10-20)
**Grundlag:** Google Research/MIT, "Towards a Science of Scaling Agent Systems" (dec. 2025, 180 konfigurationer): central orkestrator med validering holder fejlforstærkningen på ca. 4,4× mod 17× for uafhængige agenter; multi-agent giver +81 % på opgaver, der kan deles op, men −39 til −70 % på sekventiel planlægning; gevinsten falder, når én agent allerede løser over ca. 45 %, og koordineringen koster mest i værktøjstunge opgaver. Apple/Stanford, "Multi-Agent Teams Hold Experts Back" (ICML 2026): selvorganiserende hold ender op til 41 % under deres bedste ekspert, fordi de mægler kompromiser mellem eksperten og de andre i stedet for at følge eksperten. Apple/EPFL (sep. 2026): en minimal enkeltagent slog fire multi-agent-systemer på MLE-bench.

| Princip fra forskningen | Sådan er Engineer Any House bygget |
|---|---|
| Central orkestrator med validering | Projektlederen orkestrerer; fagagenter taler aldrig med hinanden; hver leverance valideres af en uafhængig kontrolagent |
| Parallelt kun, hvor opgaven kan deles op | Fase 1 og uafhængige fag kører parallelt; afhængige fag og returer på samme snitflade i rækkefølge |
| Sekventiel planlægning i én agent | Tidsplan, montage, budget og kontrolplan (fase 3) laves af projektlederen alene, ikke af fagene |
| Følg eksperten, mægl ikke | **Ny:** domæneforrang ved konflikter mellem fag (`coordination.md`): ejerfaget har forrang i sit domæne, ingen mellemløsninger eller gennemsnit, og indvendinger går til ejerfaget – ikke til debat mellem fagene. Eval-casen `byg/evals/conflict-domain-precedence` |
| Værktøjstunge opgaver i én agent | `structural-engineer` og `bim-modeller` deles ikke op i flere agenter. Deterministiske værktøjer er kontrollen (`fem.py`/`statik.py`-genkørsel, `bim.py check` og `compare`); hjælpeagenter kun til uafhængig verifikation |
| Ekstra agenter skal fange fejl, den enkelte ikke fanger | **Ny:** kontrol-armen (`scripts/review_ab.py`) måler kontrollens præcision, recall og nettogevinst på eksamenssættet, så kontrolniveauet pr. fag kan sættes efter data |

**Målt (2026-10-20, F-012, én kørsel af udviklingssættet, kontrol på Sonnet uden internet):**

| Fag | Bestået uden → med kontrol | Forkerte svar fanget | Rigtige svar afvist (heraf skadet af returen) | Pris pr. bestået |
|---|---|---|---|---|
| el | 72 → 70 af 75 | 0 af 3 | 4 (2) | 0,071 → 0,132 $ |
| vvs | 68 → 68 af 72 | 0 af 4 | 2 (0) | 0,074 → 0,108 $ |

Kontrollen fangede ingen af de 7 forkerte svar, og alle 6 afvisninger ramte rigtige svar. Halvdelen af de falske fund gjaldt fagagentens påstand om, at en regel var "efterprøvet mod sik.dk/bygningsreglementet.dk", som kontrollen ikke kunne efterprøve. Ét fund var en faglig fejl i kontrollen selv (RCD-krav i eksisterende installationer). Forbehold: eksamen er korte opgaver med facit, og kontrollen kørte uden internet. I rigtige sager kan kontrollen efterprøve mod primærkilder og fange fejl i grænseflader, sagsforhold og helhed, som eksamen ikke måler. Næste skridt: sammenlign med returandelen i rigtige sager (`usage.py`), og lad fagagenten kun skrive "efterprøvet", når den selv har efterprøvet i denne leverance.

**Rigtige sager (domme i `byg-cases/*/quality/`, 181 leverancer, oktober 2026):** 56 % blev afvist i forsøg 1, og 94 % endte godkendt. Af de 255 blokerende fund i forsøg 1 handlede ca. 60 % om sammenhængen med sagen (grænseflader, andre fags notater, beslutningslog, ejendomskort), ca. 13 % om tal og beregning, ca. 11 % om kilder og dokumentation og ca. 7 % om sikkerhed og lovkrav (søgeordsbaseret opdeling). Kontrollens værdi ligger altså i sagskonteksten, som eksamen ikke har.

**Besluttet (2026-10-20):**
- `REVIEW-LEVEL: stikprøve` for enkeltstående fagspørgsmål uden sag (`/byg:ask`, intet `PHASE:`), aldrig el og statik og aldrig ved en sikkerhedsfunktion (`fuld`). Hooken udtager deterministisk ca. hver tredje ud fra leverance-ID'et (`trade-registry.json`, `stikproeve`); ikke udtagne afleveres uden kontrol og markeres. Leverancer i en sag kontrolleres altid.
- Kildedisciplin: fagagenten skriver kun "efterprøvet", når den selv har slået op i opgaven; kontrollen bedømmer selve reglen, ikke påstanden om efterprøvning (F-014). Målt på F-012's 13 fejlramte opgaver: falske afvisninger 6 → 2,5 pr. kørsel og ingen skadede svar (før 2); kontrollen fanger stadig ingen forkerte svar på eksamen.

 Eksamen viser, at fagagenten består 87–100 % af udviklingsopgaverne. Over Googles tærskel på ca. 45 % skal kontrollen bevise sin værdi: lav præcision betyder returer for intet. Kontrol-armen afgør pr. fag, om `let` kontrol skal beholdes, gøres til stikprøve eller kun bruges ved sikkerhedsfunktioner. Ændringer i kontrolniveau besluttes først ud fra målingen (forsøgsloggen) og returandelen i rigtige sager (`usage.py`).

## Hvem der udfører (2026-11-21)
**Krav:** pluginet kender hverken brugerens faglige baggrund eller land, så det kan ikke afgøre, om brugeren selv må udføre et arbejde.

**Valg:** agenterne tager ikke stilling til autorisation, certificering eller gør-det-selv-grænser og tilføjer ingen forbehold om det (fælles protokol, afsnit 2). Kun ved et direkte spørgsmål om, hvem der må udføre arbejdet, svarer de ud fra dansk regelgrundlag med én linje om, at reglerne afhænger af land og baggrund. Kontrollen rejser aldrig fund for manglende autorisationsforbehold, men et uopfordret forbehold er et mindre fund (kontrolprotokollen, afsnit 2, punkt 1). Den generelle ansvarsfraskrivelse står i `README.md` og `README.da.md`. Sikkerhedsadvarsler og projektets egne krav (byggetilladelse, statisk dokumentation, screening) er uændrede. Videnbasernes fakta om autorisation (fx Sikkerhedsstyrelsens gør-det-selv-liste) bliver stående til brug ved direkte spørgsmål.

## Brugerens svar og lukninger (2026-11-21)
**Problem:** pluginet spurgte om det samme igen og igen, også efter "spørg ikke igen". Fuld RCA: `docs/rca-2026-11-21-repeated-questions.md`.

**Grundårsag:** brugerens svar havde intet sted at bo, som alle kilder til "åbne punkter" respekterer. Svar stod kun i beslutningsloggen (fritekst, kun de sidste 15 linjer læses ved genoptagelse), mens godkendte fagnotater, hold points og mindre fund aldrig ændres. Hver ny session, hvert compact og hvert overblik afledte derfor de samme punkter igen. Det blev forstærket af tre ting: anbefalinger blev logget som betingelser for brugerens valg, branch-beslutninger blev ikke delt med hovedsagen, og kontrollen krævede primærkilde for brugerens gengivelse af et myndighedssvar.

| Komponent | Design |
|---|---|
| `closed-by-user.md` | Register i hovedsagen (branches bruger hovedsagens) med brugerens ord ordret, hvad rækken lukker (HP, fund, risici, spørgsmål) og hvad den betyder. Skrives straks af projektlederen. Gælder frem for ældre fagnotater, hold points, risici og domme, også godkendte, uden revision |
| Hook (`review_gate.py`) | Efter compact genindlæses registret før `status.md`. PreCompact bevarer lukninger og skelner dem fra åbne spørgsmål |
| Filtrering | `/byg:status` læser registret først. Projektlederen filtrerer alle spørgsmål og åbne punkter (domme, fagrapporter, hjælpeagenter) mod det, før de når brugeren eller `status.md` |
| Fag og kontrol | Stien står i fagforespørgslen og kontrolkaldet. Kilde B er grundlag, krav om dokumentation er aldrig et fund, valget kontrolleres, som brugeren traf det, og genåbning er et mindre fund |

## Videnmodel
Fagviden (gælder alle huse) og sagsviden (gælder ét hus) holdes adskilt. Hver oplysning står ét sted med kilde og dato.

| Lag | Slags | Placering | Livscyklus |
|---|---|---|---|
| Kanon | Fagviden | `plugins/*/skills/*/references/` | Versioneret i repoet; review før ændring |
| Agenthukommelse | Fagviden, ikke forankret endnu | `~/.claude/agent-memory/<agent>/` (memory: user), én mappe pr. fag | Fagagenten kuraterer selv; aldrig sagsdata |
| Videnbank | Lokal fagviden og sagsindeks | `${CLAUDE_PLUGIN_DATA}/knowledge-bank/` (byg) | Overlever plugin-opdateringer; brugeren accepterer |
| Ejendomskort | Sagsviden om huset (lang) | `byg-cases/properties/<property-id>.md` | Så længe huset; kun projektlederen skriver; afsnit pr. fag |
| Sagsmappe | Sagsviden om projektet (kort) | `byg-cases/<sag-id>/` i arbejdsmappen | Pr. projekt; høstes ved afslutning |

**Lagdeling uden ekstra mekanik (vurderet 2026-10-04):** kun indekset (agentens `MEMORY.md`, skill-indgangen) ligger i konteksten; resten læses afsnitsvis. Platformen giver hver fagagent sin egen hukommelsesmappe, og et fag læser kun sit eget afsnit af ejendomskortet. En fuld lagmodel med budgetter, forfremmelse og hook-håndhævelse blev fravalgt: hukommelse er 3–5k tokens pr. fagkørsel, og der var ingen krydslæsninger mellem fag. Den bygges først, hvis `scripts/usage.py` viser et reelt problem. Gevinsten ligger i korrekthed: husets fakta ét sted og fast erfaringshøst, når en sag afsluttes.

## Dataseparation
Repoet er privat indtil videre (GitHub: `savnik/engineer-any-house`), men det skal offentliggøres på sigt, og hele historikken følger med. Reglerne gælder derfor allerede nu, som var det offentligt. Konkrete sager, brugerens data og hemmeligheder må aldrig komme i det.

| Zone | Hvor | Må indeholde | Må aldrig |
|---|---|---|---|
| **Repo (privat, offentliggøres)** | Dette repo | Generisk faglig viden, skabeloner, kode og testdata (evals, testadresser, fixtures) | Sager, sag-id'er, tekst fra sagsmapper, ejeroplysninger, hemmeligheder |
| **Brugerdata (lokalt)** | Sagsmapper: `byg-cases/` i brugerens arbejdsmappe · Videnbank: `${CLAUDE_PLUGIN_DATA}/knowledge-bank/` · Agenthukommelse: `~/.claude/agent-memory/` · Kontroltilstand: `${CLAUDE_PLUGIN_DATA}/kontrol/` | Alt om de konkrete sager | Ligge i repoet eller i `${CLAUDE_PLUGIN_ROOT}` |
| **Hemmeligheder (lokalt)** | `~/.config/<plugin>/` (chmod 600) eller miljøvariabler | API-nøgler | Stå i kode, logs, output, sagsmapper, commits eller PR'er |

**Overgangen sag → kanon** er det eneste sted, hvor viden flytter fra brugerdata til repoet. Den sker via forankringskøen (`/byg:lessons`), og forslaget skal være generaliseret. Det må ikke indeholde sag-id, adresse, navne, firmaer, datoer, beløb eller mål fra sagen, kun den faglige pointe og kilden (norm, RCA-kategori). Sag-id'et står i forankringskøen, som er lokal, ikke i repoet.

**Håndhævelse:** `scripts/check_data.py` kører i `validate.py` og som git pre-commit-hook (`git config core.hooksPath scripts/hooks`). Den afviser:
- sagsmapper, sagsfiler, rapporter og PDF'er i repoet
- API-nøgler (den lokale nøgle og generiske mønstre)
- sag-id'er fra den lokale videnbank og termer fra `~/.config/engineer-any-house/private-termer.txt`
- tekstlinjer kopieret fra de sagsmapper, der er registreret i videnbankens `cases.md` (kolonnen Sti) eller i `~/.config/engineer-any-house/case-dirs.txt`

De lokale kilder findes ikke i CI. Der kører kun strukturtjek og nøglemønstre. Tjek derfor altid lokalt før push.

## Platformnoter (verificeret september 2026, Claude Code 2.1.282)
- Plugin-agenter ignorerer `hooks`, `mcpServers`, `permissionMode` og `initialPrompt` i frontmatter → håndhævelse sker via pluginets `hooks/hooks.json`.
- `memory` på en agent tilføjer automatisk Write/Edit → kontrolagenter har ingen memory.
- Subagenter kan nestes (standard 3 lag); plugin-agenter hedder `<plugin>:<agent>`.
- PreToolUse kan afvise via `permissionDecision: deny`; SubagentStop/Stop kan blokere med `decision: block`; `stop_hook_active` forhindrer uendelige løkker; exit 1 blokerer ikke.
- claude.ai-chat kører hverken subagenter eller hooks; Cowork kører begge (hooks bør testes manuelt).
- Cowork installerer `.plugin`-filer (zip af plugin-mappen) uden afhængighedsopløsning → samlet pakke `byg`.
- Plugins med `bin/` kan ikke bruges i Cowork → ingen `bin/`.

## Begrænsninger og risici
- Normer bag betalingsmur (DS m.fl.) kan ikke efterprøves direkte; kontrollen skal da skrive det under `usikkerheder`.
- Punkter markeret T er ikke verificeret; se "Roadmap".
- Hooks kræver python3; uden python3 er loopet kun instruktionsbaseret. BIM- og statikværktøjerne kræver Python 3.11 eller uv (som selv henter en Python).
- Stop-hooken blokerer én gang pr. stop (for at undgå uendelige løkker) – en model kan i princippet afslutte ved andet forsøg.
- Kontrolagentens strenghed skal kalibreres på rigtige sager (afvisningsrate, fund pr. runde, kontrolsvigt).
- Agentkontrol er ikke lovpligtig kontrol og ændrer ikke ansvarsforhold.

## Roadmap
1. Verificér T-punkter (murer: KC-recepter, DS/EN-udgaver, riller, kvartsstøv; tømrer: C18/C24, NTR, vinduesmontage, brand i småhuse; netselskab; skorstensfejer) og markér V med dato.
2. Forbedringer via CI-agenten (`claude --agent ci-improvement`), først F-007 (mål støjen, så beslutningsreglens grænser bliver empiriske). Udbyg eksamenslaget til de øvrige fag; kør evals for alle plugins og loop-evalen med `byg-team` installeret; tilføj eval-cases fra første RCA'er.
3. Test hooks i Cowork med den samlede pakke.
4. Kalibrér kontrollen: mål afvisningsrate, antal runder og kontrolsvigt pr. fag; justér rubric-versioner.
5. Nye fag via `scripts/new_trade.py` (fx kloak, tag, gulv) – altid med kontrolagent.
