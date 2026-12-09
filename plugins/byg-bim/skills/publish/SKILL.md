---
name: publish
description: Offentliggør sagens BIM-hovedmodel og dens åbne forslag som én privat claude.ai-Artifact, der kan åbnes på telefonen (drej og zoom med fingrene, tryk på en bygningsdel for mål og data, mål mellem to punkter, skift mellem hovedmodel og forslag), og opdatér den samme Artifact hver gang – aldrig en ny. Brug, når brugeren kalder /byg-bim:publish eller beder om at se modellen eller et forslag på telefonen ("vis modellen på telefonen", "opdatér telefonvisningen", "jeg vil se forslaget på telefonen"), og når `bim.py merge`, `apply` eller `propose` skriver linjen TELEFONVISNING.
argument-hint: "[sag-id eller sti til sagsmappe/bim-mappe]"
---

# Telefonvisning af BIM-modellen

Offentliggør for: $ARGUMENTS

Hver sag har højst **én** Artifact. Første kørsel opretter den og gemmer linket i `<sagsmappe>/bim/published.json`; hver senere kørsel opdaterer den samme. Siden er en kopi af hovedmodellen og sagens åbne forslag (`proposals/*.yaml`), som de var, da den blev lavet: den taler ikke med computeren, kan ikke ændre modellen og har hverken Review eller Approve. Den åbner altid i hovedmodellen. Et forslag vælges i sidens modelvælger og vises med det, det ændrer (nyt, ændret, nedrives, fjernet), og med mærket "not approved" – det godkendes eller afvises ved computeren. Den lokale visning med live opdatering er `/byg-bim:viewer`.

## Hvad der forlader computeren

Siden lægges i brugerens egen claude.ai-konto som en privat Artifact. Den indeholder hovedmodellens geometri, hvert elements linje fra `model.yaml` (med mål, kilde og `ref`-tekst), etagerne og sagsmappens navn – og det samme for hvert åbent forslag i `proposals/*.yaml` sammen med forslagets navn og dets forskel mod hovedmodellen. Altså også arbejde, der endnu ikke er godkendt. Ikke trukne forslag (`proposals/withdrawn/`), historik, tegninger, fagnotater eller andre filer fra sagen.

- **Første gang** i en sag: sig i en eller to linjer, hvad der lægges op og hvor – også at åbne forslag følger med – før du offentliggør. Opret kun, når brugeren har bedt om telefonvisningen. Derefter gentages det ikke.
- **Opdateringer** kræver intet nyt ja: `published.json` er brugerens stående ønske om, at kopien følger modellen og dens åbne forslag.
- Artifacten forbliver privat. Del den ikke, ændr ikke, hvem der kan se den, og fastgør den ikke, medmindre brugeren beder om det.

## Trin

1. **Find bim-mappen** (mappen med `model.yaml`) som skill `viewer`: en angivet sti eller et sag-id (`byg-cases/<sag-id>/bim`), ellers den sag, chatten arbejder i. Er der flere mulige, så spørg. Findes der ingen `model.yaml`, så sig det, og stop.
2. **Lav kopien:**
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/bim-knowledge/scripts/bim.py" snapshot <bim-mappe>
   ```
   Er `${CLAUDE_PLUGIN_ROOT}` ikke udfoldet, så find scriptet med Glob `**/bim-knowledge/scripts/bim.py` under `~/.claude/plugins/`. Kommandoen skriver `index.html`, `model.json` (hovedmodellen: elementdata og selve modellen) og én `proposal-<navn>.json` pr. åbent forslag i `<bim-mappe>/out/phone/` og udskriver, hvilke forslag der er med (`forslag med: …`), stierne og det gemte link. **Filsættet er præcis de stier, udskriften nævner** – det skifter, når forslag kommer til eller forsvinder. Slutkode 1 (`SNAPSHOT-FEJL`): hovedmodellen kan ikke bygges – vis fejlene, og offentliggør intet; den offentliggjorte kopi bliver, som den er. Linjen `forslag UDELADT: <navn> …` betyder, at det forslag ikke kunne bygges og ikke er med: offentliggør resten, og sig det til brugeren med navn og årsag.
3. **Der er et gemt link** (`published.json`: `{"url": "…", "slug": "…"}`): opdatér den Artifact. Hent dens nuværende version (uden at læse sidens indhold), og offentliggør alle filer fra trin 2 – hver under sit eget filnavn (`index.html`, `model.json`, `proposal-….json`) – til samme `slug` med den version som `base_version` og `mode: "replace"`, så filer for forslag, der er flettet eller trukket tilbage, forsvinder fra Artifacten. Kan værktøjet ikke `replace`, så hent Artifactens filliste, og angiv de `proposal-*.json`, der ikke længere er i udskriften, i `remove`. Angiv hverken titel eller ikon. Afvises kaldet, fordi versionen er forældet, så hent versionen igen og prøv én gang til. Siden laves forfra hver gang, så intet i den gamle version skal flettes.
   - Findes Artifacten ikke længere, så sig det, og spørg, om der skal oprettes en ny. Opret den kun på et ja, og overskriv det gemte link.
   - Offentliggør aldrig uden `slug`, mens der er et gemt link – det giver en visning nummer to.
4. **Der er intet gemt link:** sig, hvad der lægges op (se ovenfor). Offentliggør alle filer fra trin 2 (hver under sit eget filnavn) som en ny Artifact med titlen `BIM <sagsmappens navn>` og ikonet `house`. Skriv svaret til `<bim-mappe>/published.json` som `{"url": "…", "slug": "…"}`, og fortæl brugeren, at filen holder linket: slettes den, opdateres kopien ikke længere, og næste kørsel opretter en ny.
5. **Svar kort:** linket, antal elementer og tidspunktet fra udskriften, hvilke forslag der er med (og hvilke der blev udeladt), og at siden åbnes i Claude-appen på telefonen under Artifacts. Første gang desuden: én finger drejer, to fingre zoomer og flytter, tryk viser bygningsdelens data, hold fingeren på en del for at vælge flere, **Highlight** gør resten gennemsigtigt, fortryd-pilen tager sidste valg eller skjul tilbage, og målebåndet måler mellem to tryk (punktet hopper til nærmeste hjørne, ellers nærmeste kant). Er der forslag med: de vælges i **Model** over knapperne, nyt er grønt, ændret orange, nedrives og fjernet rødt, og **Highlight** gør det uændrede gennemsigtigt. Mål fra modellen er kun så gode som elementets kilde. Sidens tekst er engelsk.

## Hvornår kopien er forældet

Kopien er forældet, når hovedmodellen er ændret, og når et forslag er lavet, ændret, trukket tilbage eller flettet. Har sagen en `published.json`, gælder:

- **Fletning:** `bim.py merge` og `apply` skriver `TELEFONVISNING: …`. Kør trin 2–3 i hovedtråden, når fletningen er færdig, uden at spørge, og nævn det med én linje i svaret. Det flettede forslag forsvinder dermed også fra telefonen.
- **Nyt eller ændret forslag:** `bim.py propose` skriver `TELEFONVISNING: forslaget <navn> …`. En forslagsfil rettes i hånden, så værktøjet ser ikke, hvornår den er færdig: kør trin 2–3, når forslaget bygger og er klar til at blive set (typisk når brugeren bedes tage stilling til det), og igen når det er rettet efter brugerens bemærkninger – ikke efter hver enkelt rettelse.
- **Trukket forslag** (flyttet til `proposals/withdrawn/` eller slettet): kør trin 2–3, så det forsvinder fra telefonen.

En fagagent har ikke Artifact-værktøjet: den giver linjen videre i sit svar, og hovedtråden opdaterer. En fletning med **Approve** i den lokale visning ses ikke af nogen chat – kopien opdateres ved næste kørsel af denne skill.

## Værktøjet tager kun én fil

Kan sessionens Artifact-værktøj kun offentliggøre én HTML-fil, så kør trin 2 med `--single`: så ligger hovedmodel, forslag og data inde i `index.html` (typisk 1–10 MB pr. model, og hele filen hentes ved første indlæsning). Offentliggør filen fra dens sti.

## Intet Artifact-værktøj

Har sessionen intet Artifact-værktøj, så sig det, og offentliggør ikke på anden vis. Tilbyd den lokale visning (`/byg-bim:viewer`). Rør ikke det gemte link.

## Aldrig

- Aldrig læse `model.json`, en `proposal-*.json` eller en `--single`-side ind i chatten – hverken filen eller den offentliggjorte udgave: de er flere MB base64.
- Aldrig rette i `out/phone/` i hånden eller lægge andet fra sagen på siden.
- Aldrig oprette en ny Artifact for en sag, der har et gemt link.
- Aldrig vise et forslag som hovedmodel: `model.json` er altid `model.yaml`, og et forslag ligger kun i sin egen `proposal-*.json`, som `bim.py snapshot` har skrevet. Omdøb, kopiér eller byt aldrig filerne.
- Aldrig kalde et forslag på telefonen godkendt eller godkende det derfra: godkendelse sker ved computeren (Approve i den lokale visning, eller `merge`/`apply` efter brugerens ja).
