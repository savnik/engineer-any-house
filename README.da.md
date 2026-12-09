# Engineer Any House (dansk)

*[English](README.md)*

Danske byggefaglige ekspertagenter til Claude Code og Claude Cowork: en **projektleder**, der interviewer, planlægger og koordinerer, **fagagenter på mesterniveau** (vvs, el, murer, ventilation, maler, tømrer, statiker, arkitekt, anlægsgartner, BIM) og en **uafhængig kvalitetskontrol** med én kontrolagent pr. fag. Hver leverance kontrolleres hårdt og kildebaseret. Afviste leverancer sendes retur med fund, og efter 3 afviste forsøg stoppes der med root cause-analyse.

> Agenterne rådgiver og planlægger. De erstatter ikke autoriserede håndværkere, certificerede rådgivere, lovpligtige kontroller eller kommunens byggesagsbehandling. Viden markeret **T** skal verificeres, før den bruges som krav.

## Se det i 3D

Eksempelhuset fra repoet, bygget og regnet af værktøjerne i CI. Klik på et billede for at åbne den interaktive visning.

| BIM-model (IFC4) | FEM-model (vægge og dæk som skaller) |
|---|---|
| [![BIM-model af eksempelhuset](docs/img/bim.png)](https://savnik.github.io/engineer-any-house/bim/) | [![FEM-model med von Mises-spændinger](docs/img/fem.png)](https://savnik.github.io/engineer-any-house/fem/) |
| Bygget med `bim.py build`, eksporteret til glTF med `bim.py export` | Regnet med `fem.py calc`, vist med `fem.py view`: vælg lastkombination og resultat |

### På telefonen

`/byg-bim:publish` lægger en kopi af sagens BIM-model i din Claude-app som én privat Artifact og opdaterer den samme efter hver flettet ændring, så modellen er med på pladsen, også når computeren er slukket. Åbne forslag er med og vælges på siden, markeret som ikke godkendt og med nyt, ændret og fjernet i farver. Én finger drejer, to fingre zoomer og flytter. Tryk på en bygningsdel for at se dens mål, kilde og linje i modellen. Målebåndet måler den korteste afstand mellem hjørner, kanter og flader med fang, og er en bygningsdel valgt, viser det dens mål og måler fra dens midte. Klik på billedet for at prøve det med eksempelhuset. Sidens tekst er engelsk.

<a href="https://savnik.github.io/engineer-any-house/phone/"><img src="docs/img/phone.png" alt="Eksempelhuset i telefonvisningen: en væg er valgt, og målebåndet måler fra dens midte til et hjørne" width="300"></a>

VVS-agenten tegner samme hus' installation som et principdiagram ([SVG-kilde](plugins/byg-plumbing/skills/plumbing-knowledge/assets/schematic-example-house.svg), metode i [schematic.md](plugins/byg-plumbing/skills/plumbing-knowledge/references/schematic.md)). Klik for at åbne det i fuld størrelse.

[![Principdiagram for eksempelhusets VVS](docs/img/plumbing.png)](https://savnik.github.io/engineer-any-house/plumbing/schematic.svg)

## Plugins
| Plugin | Indhold |
|---|---|
| `byg-team` | Meta-plugin – installerer alle nedenstående |
| `byg` | Projektleder-skill og -agent, kommandoer `/byg:…`, sagsmappe og videnbank |
| `byg-review` | 11 kontrolagenter (10 fag + projekt), kontrolviden, hooks der håndhæver loopet |
| `byg-data` | Skill `ejendomsdata`: henter BBR, matrikel, lokalplan, fredning, jordforurening, grundvand, klima, energimærke og vurdering ud fra en adresse (Python-stdlib-script, ingen persondata). Valgfri gratis Datafordeler-nøgle i `DATAFORDELER_API_KEY` eller `~/.config/byg-data/datafordeler_api_key` – aldrig i repoet |
| `byg-plumbing` · `byg-electrical` · `byg-masonry` · `byg-ventilation` · `byg-painting` · `byg-carpentry` | Fagagent, videnbase (normgrundlag, faglig praksis, tjeklister, erfaringsblade), hukommelse og evals |
| `byg-structural` | Statiker (`structural-engineer`): rådgivende om bærende konstruktioner – hvad er bærende, vægfjernelse, bjælker og vederlag, bjælkelag, tag, fundering, revner og sætninger, midlertidig understøtning og review af statisk dokumentation. Alle konkrete beregninger i en FEM-model med `fem.py` (PyNite: PNG-tegninger og interaktiv HTML, eget Python-miljø), lastopgørelse og håndkontrol med `statik.py` (Python-stdlib). Overslag mærkes altid som overslag; den statiske dokumentation til byggesagen udarbejdes af den ansvarlige statiker |
| `byg-architecture` | Arkitekt (`architect`): rådgivende om planløsning og disposition, tilbygning, kvist, tagetage og facade samt myndighedsscreening – byggetilladelse eller undtagelse, etageareal og bebyggelsesprocent, højde og afstand til skel, lokalplan, servitutter og bevaring. Beskriver planen, så `bim-modeller` kan tegne den som BIM-forslag; ansøgningsprojektet udarbejdes af den ansvarlige arkitekt |
| `byg-landscape` | Anlægsgartner (`landscaper`): belægning, indkørsel og terrasser (opbygning, fald væk fra huset, fri sokkel), regnvand og LAR (faskine, nedsivningstest, tilladelse), terrænfald og omfangsdræn, terrænregulering og støttemure, hegn og hække ved skel, træer, beplantning og pleje. Kloakarbejde henvises til autoriseret kloakmester |
| `byg-bim` | BIM-modellør (`bim-modeller`) og uafhængig sammenligner (`bim-comparer`), værktøjet `bim.py` (modelspec i YAML → IFC4 med IfcOpenShell, kontrol mod buildingSMART-regler/IDS/BBR, planer, snit, facader og 3D som PNG, afkodning af PDF-tegninger og sammenligning af tegning og model) og skills `drawing-import`, `viewer` (lokal 3D-visning med Review og Approve) og `publish` (modellen på telefonen som privat Artifact). Værktøjet opretter selv sit Python-miljø i `~/.local/share/byg-bim/venv` (`bim.py setup`, kræver netværk første gang) |

Fag-plugins og `byg` afhænger af `byg-review`, så kontrollen altid følger med.

## Installation

**Claude Code (anbefalet)** – fra en lokal mappe eller et git-repo:
```
/plugin marketplace add ./engineer-any-house
/plugin install byg-team@engineer-any-house
```
eller i terminalen: `claude plugin marketplace add ./engineer-any-house` og `claude plugin install byg-team@engineer-any-house`. Genstart sessionen efter installation.

**Claude Cowork** – upload den samlede pakke `byg.plugin` (bygges med `python3 scripts/package.py`). Den indeholder alle agenter, skills og hooks i ét plugin ved navn `byg`, så navnene bliver `byg:plumber`, `byg:plumbing-review` og kommandoerne `/byg:new-project` osv.

Installér **enten** marketplacet **eller** den samlede pakke – ikke begge (begge hedder `byg`).

**Krav:** `python3` på PATH til hooks. Uden python3 fejler hooks ikke-blokerende; kontrol-loopet følges så kun via instruktionerne og håndhæves ikke.

## Brug
| Kommando | Formål |
|---|---|
| `/byg:new-project <beskrivelse>` | Interview → sagsmappe → kontrolleret projektgrundlag → fagplan |
| `/byg:coordinate [sag]` | Fagforespørgsler med kvalitetskontrol, integration og samlet plan |
| `/byg:status [sag]` | Fase, næste skridt, åbne spørgsmål og kontrolstatus |
| `/byg:ask <fag> <spørgsmål>` | Hurtigt fagspørgsmål med kontrolleret svar |
| `/byg:lessons [sag]` | Høst erfaringer og RCA-læring til videnbanken |
| `/byg:new-trade <fag-id>` | Opret nyt fag med kontrolagent |
| `/byg:doctor [byg-cases]` | Tjek uden at ændre noget: Python, plugin-versioner, hooks, kontroltilstand, BIM- og FEM-miljø, sagsmappe |

Projektlederen kan også køre som hovedagent: `claude --agent byg:project-manager`. Fagagenterne kan kaldes direkte (fx `@byg-plumbing:plumber`), men kaldet skal have en `DELIVERABLE:`-linje, og svaret kontrolleres – hooken fortæller hvordan.

Sager gemmes i `byg-cases/<ÅÅÅÅ-MM-DD>-<navn>/` i arbejdsmappen.

## Kvalitetskontrol-loopet
0. Projektet kører i faser med gates (`byg/skills/project-manager/references/phases-and-gates.md`): **0** afklaring og Definition of Ready pr. fag → **1** dispositionsforslag → **2** design og design freeze → **manuel gate: brugeren godkender løsningen (`Approve G2 <case-id>`)** → **3** samlet plan (tidsplan, budget, montage) → **4** udbud og udførelse. Ændringer efter design freeze samles i `changes.md`. Ved G1 laver projektlederen grænsefladeregistret og prissætter fag uden agent. G2 kræver brugerens accept af åbne punkter. Hold points hedder `HP-<FAG>-n` fra start. Kontrolniveau `let` eller `fuld` efter fase og risiko.
1. Hver opgave får et leverance-ID `<sag-id>/<fag-id>/<nr>` (første linje i prompten: `DELIVERABLE: …`).
2. Fagagenten leverer et fagnotat med kilder.
3. Fagets kontrolagent (Sonnet, ved `REVIEW-LEVEL: full` Opus, kun læse- og søgeværktøjer, egen kontrolviden, ingen adgang til fagagentens ræsonnement) laver et hårdt review og afgiver en JSON-dom: **godkendt** eller **afvist** med fund klassificeret som kritisk, væsentlig eller mindre – blokerende fund skal have krav, kilde og evidens.
4. Afvist → de blokerende fund (kritisk og væsentlig) sendes ordret retur til fagagenten, som kun retter de berørte afsnit. Mindre fund sendes ikke retur. Højst 2 forsøg pr. runde. Forsøg 1 er det fulde review. Forsøg 2 tjekker kun lukning og regressioner (fund-fastlåsning). Kontrolniveauet (`let` eller `fuld`) følger opgavens risiko.
5. 2. afvisning → eskalering til brugeren. Skriver brugeren `Ny runde <leverance-id>`, følger en root cause-analyse med 5 Why-metoden i `quality/RCA-….md`, læringen implementeres i fagagenten (hukommelse og repo), og en ny runde med 2 forsøg starter under samme leverance-ID. Højst 2 runder.
6. Projektlederens egne leverancer (projektgrundlag, samlet plan) kontrolleres af `project-review`.
7. **BIM og tegningsimport:** en tegning afkodes først grundigt (`afkodning.yaml`, kontrolleret mod tegningen selv), derefter bygges modellen. Hjælpeagenten `bim-comparer` holder originalen op mod samme visning tegnet fra modellen og sender afvigelser retur til `bim-modeller` (højst 3 sammenligninger, rettelser bruger ikke af kontrolforsøgene). Til sidst den formelle kontrol med `bim-review`. Se skill `drawing-import`.

**Stikprøve:** enkeltstående fagspørgsmål uden sag (`/byg:ask`) kontrolleres som stikprøve: hooken udtager ca. hver tredje, og de øvrige svar markeres "Ikke kvalitetskontrolleret". El, statik og sikkerhedsfunktioner kontrolleres altid, og det samme gør alle leverancer i en sag (se `ARCHITECTURE.md`, "Multi-agent-arkitektur").

Hooks i `byg-review` håndhæver: leverance-ID, rækkefølge (fag før kontrol), korrekt kontrolagent, gyldig dom, fase-gate (plan i fase 3+ kun med godkendt designgrundlag), fund-fastlåsning (nye blokerende fund i forsøg 2–3 kræver `nyt_grundlag`), maks. 3 forsøg pr. runde og 3 runder, ny runde kun efter RCA med implementeret forbedring, ingen ændring af godkendte leverancer uden nyt ID, og ingen afslutning af sessionen med ukontrollerede eller afviste leverancer eller manglende RCA. Domme gemmes i `<sagsmappe>/quality/`, tilstand og log i pluginets datamappe.

**Parallelle fag uden skrivekonflikter:** hver fil i sagen har én ejer. Et fag skriver kun sit eget notat, bilag og sine egne mapper. Ændringer i grænseflader, risici, kontrolplan og ejendomskort lægger faget som forslag i `proposals/`, og hooken fletter dem ind på rækkeniveau, når leverancen godkendes (med konfliktstop, hvis projektlederen har ændret de samme rækker imens). `byg-cases/` er et lokalt git-repo, som hooken committer til ved hver aflevering, dom og fletning. Kontrollens forsøg 2–3 får diffen siden sidste kontrollerede version. Repoet pushes aldrig; slå det fra med `BYG_GIT=0`. Status: `python3 <byg-review>/hooks/review_gate.py status`.

I **claude.ai-chat** kører hverken subagenter eller hooks; der markeres svar som "IKKE UAFHÆNGIGT KVALITETSKONTROLLERET".

**Hold sessionerne korte.** Hvert svar læser hele samtalen igen, så en lang session gør selv korte spørgsmål dyre. Brug én session pr. opgave, og fortsæt en sag i en ny session med `/byg:status <sag-id>`. Sagsmappen husker resten. Hooken minder dig om det, når samtalen passerer ca. 200k tokens. Fra 300k starter den ikke nye leverancer i sessionen (igangværende kan gøres færdige), før du selv skriver `Continue here`; det gælder, til samtalen er vokset med 100k. Mål forbruget ved at køre `python3 <engineer-any-house>/scripts/usage.py --since <dato>` fra din arbejdsmappe.

## Viden og forankring
1. **Kanon** i pluginenes `references/` (normgrundlag med status V/T, faglig praksis, tjeklister, erfaringsblade) og kontrolviden i `byg-review`.
2. **Agenthukommelse** pr. fagagent (`memory: user`).
3. **Videnbank** i projektlederens datamappe: sagsindeks, lokale erfaringsblade, forankringskø.
4. **Ejendomskort** pr. hus (`byg-cases/properties/<property-id>.md`): husets faste fakta med kilde og dato, delt i afsnit pr. fag og fælles for alle sager på ejendommen.
5. **Sagsmappe** pr. projekt.

Fagviden og sagsviden holdes adskilt: agenternes hukommelse er kun til fagviden. Når en sag afsluttes, høster projektlederen den (`/byg:lessons`): husets fakta går til ejendomskortet, og fagviden går til videnbanken og forankringskøen. Accepterede kanon-kandidater indarbejdes i repoet med ny version.

## Ansvarsfraskrivelse: hvem der må udføre arbejdet
Pluginene kender hverken din faglige baggrund eller det land, du bor i. De tager derfor **aldrig stilling til, om du selv må udføre arbejdet, eller hvem der må** (autorisation, certificering, gør-det-selv-grænser), og de beskriver løsninger og udførelse fuldt ud uden forbehold om det. Det er dit eget ansvar at undersøge, hvilke regler der gælder for dig og dit projekt, og at arbejde, der kræver autorisation eller certificering der, hvor du bor, udføres af en, der har den. Kun hvis du direkte spørger, om du selv må, eller hvem der må, svarer agenterne – ud fra danske regler.

Agenterne advarer stadig om sikkerhed og peger på tilladelser, anmeldelser og dokumentation, som selve projektet kræver (fx byggetilladelse, statisk dokumentation eller screening for problemstoffer). Rådgivningen erstatter ikke en fagperson, der ser huset, og er hverken et underskrevet projekt eller juridisk bindende dokumentation.

## Data og privatliv
Sager og brugerdata ligger kun lokalt: sagsmapper i `byg-cases/` i din arbejdsmappe, videnbank og kontroltilstand i pluginets datamappe og API-nøgler i `~/.config/`. Intet af det kommer i pluginet. Læring fra sager kommer kun i repoet som generaliseret viden via `/byg:lessons`. Se "Dataseparation" i `ARCHITECTURE.md`.

## Udvikling
```
shared/protocol.md          fælles protokol for fagagenter
shared/review-protocol.md   fælles protokol for kontrolagenter
plugins/<plugin>/            plugins
template/                    skabelon til nye fag (fag-plugin + kontrolagent + kontrolfil)
scripts/sync_protocol.py     indsætter protokollerne i agentfilerne (--check i CI)
shared/environment.py            fælles opsætning af værktøjernes Python-miljø (venv, uv eller pip)
scripts/sync_environment.py       kopierer shared/environment.py ind i byg-bim og byg-structural (--check i CI)
scripts/lock_environment.py       låser værktøjernes miljøer: requirements*.in → requirements*.txt (kræver uv)
pyproject.toml, uv.lock      repoets udviklingsmiljø (scripts/ og tests/ bruger kun standardbiblioteket)
scripts/new_trade.py           opretter et nyt fag og registrerer det overalt
scripts/validate.py           strukturtjek, navne, stier, protokoller, evals og hook-tests
scripts/check_data.py         dataseparation: ingen sager, brugerdata eller nøgler i repoet
scripts/hooks/pre-commit     kører check_data.py og synk-tjek før hvert commit (git config core.hooksPath scripts/hooks)
scripts/package.py               bygger dist/cowork/*.plugin, samlet byg.plugin og repo-zip
scripts/release.py             udgivelse (gren udgivelse/<version> → PR): hæver versioner ud fra release-notes/ og skriver CHANGELOG.md
.github/workflows/ci.yml     CI på hver PR: validate.py --claude, ruff, bim-tests og fem-self-test (krævet før merge til main)
release-notes/               én note pr. gren: hvilke plugins der ændres (patch/minor/major) og hvorfor
scripts/usage.py           måler token- og tidsforbrug fra de lokale transskripter (hovedtråd, fag, kontrol, retur, kald og topkontekst pr. agenttype, genlæsninger, svarlængde); --since/--until
scripts/effort_ab.py         A/B-test af agenternes effort med pluginets evals (koster tokens)
scripts/eval_trade.py          kører et fag-plugins evals uden byg-review-afhængigheden (koster tokens)
scripts/review_ab.py         kontrol-armen: måler kontrollens præcision og nettogevinst på eksamenssættet (koster tokens)
exam/<fag>/               eksamenslaget: officielle læringsmål og opgavesæt med facit (udvikling + holdout)
scripts/exam.py              tjekker dækningen af læringsmålene og kører eksamen med og uden plugin (run koster tokens)
scripts/experiment.py           forsøgslog og benchmark for forbedringer (exam/experiments.json, exam/benchmark.json)
.claude/agents/ci-improvement.md  CI-agenten: strukturerede forbedringsforsøg målt mod eksamenslaget
scripts/hooks/holdout_guard.py    CI-agentens vagt: holdout-opgaver og -svar kan ikke læses direkte
tests/test_review_gate.py   tests af kontrol-hooken
tests/test_check_data.py      tests af dataseparationen
tests/test_review_ab.py     tests af kontrol-armens parsing og opgørelse
tests/test_case_merge.py       tests af skriveret pr. fag, forslag og fletning og git i byg-cases/
tests/test_exam.py           tests af eksamenslaget (rettelogik, format og dækning)
tests/test_experiment.py        tests af forsøgsloggen, beslutningsreglen og holdout-vagten
tests/test_calc_guard.py     tests af regnevagten (statiker og structural-review må kun køre statik.py og fem.py)
tests/live-test-case.md        end-to-end testsag med tjekpunkter til en rigtig Claude Code-session
```
Efter ændringer: `python3 scripts/sync_protocol.py && python3 scripts/validate.py --claude`. Ændret en afhængighed i `requirements*.in`: `python3 scripts/lock_environment.py`, kør `setup` og testene (BIM: `bim.py setup --test` og `python -m pytest scripts/tests` i bim-miljøet).

**main er beskyttet:** alt går gennem en PR, og CI (`validate`, `lint`, `bim-tests`, `fem-self-test`) skal være grøn, og grenen ajour med main, før der kan merges. Direkte push til main afvises, også for administratorer. Kun personer med skriveadgang (i dag kun ejeren) kan merge.

**Parallelle sessioner** (flere Claude-sessioner i hver sin worktree):
- Én opgave = én worktree = én kortlivet gren. Rebase på `origin/main` før PR, og merge PR'erne én ad gangen.
- **Hæv aldrig versioner i en gren.** Læg en note i `release-notes/<gren>.md` (se `release-notes/README.md`). Efter merge laver du en gren `udgivelse/<version>` fra `origin/main`, kører `python3 scripts/release.py` og merger den som en PR. Derefter tagger du `v<version>` på main, og CI bygger og udgiver releasen (`.github/workflows/release.yml`). Pre-commit-hooken afviser versionsændringer uden for `udgivelse/*` (`BYG_UDGIV=1` tilsidesætter).
- `shared/` og agentfilernes protokolblokke: konflikter i de genererede blokke løses ikke i hånden. Løs konflikten i `shared/`, og kør `python3 scripts/sync_protocol.py`.
- Opgaver, der begge ændrer `shared/`, `trade-registry.json` eller `review_gate.py`, køres efter hinanden, ikke parallelt.

Evals (kræver login og koster tokens): `python3 scripts/eval_trade.py byg-plumbing`. Kør ikke `claude plugin eval ./plugins/byg-plumbing` direkte: fag-plugins afhænger af `byg-review`, som ikke findes i eval-sandkassen, og så indlæses pluginet slet ikke (evalen tester kun den bare model). Effort-sammenligning: `python3 scripts/effort_ab.py byg-plumbing --effort medium`. Loop-evalen `plugins/byg/evals/review-loop-plumbing` kræver, at `byg-team` er installeret.

Eksamen (kræver login og koster tokens): `python3 scripts/exam.py run electrical` (plugin-armen; basis genbruges) eller `--only-failed`. Den måler fagagenten mod basismodellen på opgaver bygget over de officielle læringsmål. Se `exam/README.md`, især reglen om holdout-sættet.

Forbedringer (continuous improvement): `claude --agent ci-improvement` i repoets rod. Agenten vælger ét forsøg ud fra `python3 scripts/experiment.py status`, måler før og efter, afgør forsøget efter beslutningsreglen og fører forsøgsloggen. Den afleverer en draft-PR. Se `exam/README.md`, afsnittet "Forbedringsforsøg".

Se `ARCHITECTURE.md` for designbeslutninger, platformnoter og roadmap.
