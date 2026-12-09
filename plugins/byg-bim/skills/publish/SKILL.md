---
name: publish
description: Offentliggør sagens BIM-hovedmodel som én privat claude.ai-Artifact, der kan åbnes på telefonen (drej og zoom med fingrene, tryk på en bygningsdel for mål og data, mål mellem to punkter), og opdatér den samme Artifact hver gang – aldrig en ny. Brug, når brugeren kalder /byg-bim:publish eller beder om at se modellen på telefonen ("vis modellen på telefonen", "opdatér telefonvisningen"), og når `bim.py merge` eller `apply` skriver linjen TELEFONVISNING.
argument-hint: "[sag-id eller sti til sagsmappe/bim-mappe]"
---

# Telefonvisning af BIM-modellen

Offentliggør for: $ARGUMENTS

Hver sag har højst **én** Artifact. Første kørsel opretter den og gemmer linket i `<sagsmappe>/bim/published.json`; hver senere kørsel opdaterer den samme. Siden er en kopi af hovedmodellen, som den var, da den blev lavet: den taler ikke med computeren, kan ikke ændre modellen og har hverken Review eller Approve. Den lokale visning med live opdatering er `/byg-bim:viewer`.

## Hvad der forlader computeren

Siden lægges i brugerens egen claude.ai-konto som en privat Artifact. Den indeholder hovedmodellens geometri, hvert elements linje fra `model.yaml` (med mål, kilde og `ref`-tekst), etagerne og sagsmappens navn – ikke forslag, tegninger, fagnotater eller andre filer fra sagen.

- **Første gang** i en sag: sig i en eller to linjer, hvad der lægges op og hvor, før du offentliggør. Opret kun, når brugeren har bedt om telefonvisningen. Derefter gentages det ikke.
- **Opdateringer** kræver intet nyt ja: `published.json` er brugerens stående ønske om, at kopien følger modellen.
- Artifacten forbliver privat. Del den ikke, ændr ikke, hvem der kan se den, og fastgør den ikke, medmindre brugeren beder om det.

## Trin

1. **Find bim-mappen** (mappen med `model.yaml`) som skill `viewer`: en angivet sti eller et sag-id (`byg-cases/<sag-id>/bim`), ellers den sag, chatten arbejder i. Er der flere mulige, så spørg. Findes der ingen `model.yaml`, så sig det, og stop.
2. **Lav kopien:**
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/bim-knowledge/scripts/bim.py" snapshot <bim-mappe>
   ```
   Er `${CLAUDE_PLUGIN_ROOT}` ikke udfoldet, så find scriptet med Glob `**/bim-knowledge/scripts/bim.py` under `~/.claude/plugins/`. Kommandoen skriver `index.html` og `model.json` (elementdata og selve modellen) i `<bim-mappe>/out/phone/` og udskriver stierne og det gemte link. Slutkode 1 (`SNAPSHOT-FEJL`): vis fejlene, og offentliggør intet – den offentliggjorte kopi bliver, som den er.
3. **Der er et gemt link** (`published.json`: `{"url": "…", "slug": "…"}`): opdatér den Artifact. Hent dens nuværende version (uden at læse sidens indhold), og offentliggør de to filer fra trin 2 (som `index.html` og `model.json`) til samme `slug` med den version som `base_version`. Angiv hverken titel eller ikon. Afvises kaldet, fordi versionen er forældet, så hent versionen igen og prøv én gang til. Siden laves forfra hver gang, så intet i den gamle version skal flettes.
   - Findes Artifacten ikke længere, så sig det, og spørg, om der skal oprettes en ny. Opret den kun på et ja, og overskriv det gemte link.
   - Offentliggør aldrig uden `slug`, mens der er et gemt link – det giver en visning nummer to.
4. **Der er intet gemt link:** sig, hvad der lægges op (se ovenfor). Offentliggør de to filer (som `index.html` og `model.json`) som en ny Artifact med titlen `BIM <sagsmappens navn>` og ikonet `house`. Skriv svaret til `<bim-mappe>/published.json` som `{"url": "…", "slug": "…"}`, og fortæl brugeren, at filen holder linket: slettes den, opdateres kopien ikke længere, og næste kørsel opretter en ny.
5. **Svar kort:** linket, antal elementer og tidspunktet fra udskriften, og at siden åbnes i Claude-appen på telefonen under Artifacts. Første gang desuden: én finger drejer, to fingre zoomer og flytter, tryk viser bygningsdelens data, hold fingeren på en del for at vælge flere, **Highlight** gør resten gennemsigtigt, fortryd-pilen tager sidste valg eller skjul tilbage, og målebåndet måler mellem to tryk (punktet hopper til nærmeste hjørne, ellers nærmeste kant). Mål fra modellen er kun så gode som elementets kilde. Sidens tekst er engelsk.

## Efter en fletning

Når `bim.py merge` eller `apply` skriver `TELEFONVISNING: …`, er den offentliggjorte kopi forældet. Kør trin 2–3 i hovedtråden, når fletningen er færdig, uden at spørge, og nævn det med én linje i svaret. En fagagent har ikke Artifact-værktøjet: den giver linjen videre i sit svar, og hovedtråden opdaterer. En fletning med **Approve** i den lokale visning ses ikke af nogen chat – kopien opdateres ved næste kørsel af denne skill.

## Værktøjet tager kun én fil

Kan sessionens Artifact-værktøj kun offentliggøre én HTML-fil, så kør trin 2 med `--single`: så ligger model og data inde i `index.html` (typisk 1–10 MB). Offentliggør filen fra dens sti.

## Intet Artifact-værktøj

Har sessionen intet Artifact-værktøj, så sig det, og offentliggør ikke på anden vis. Tilbyd den lokale visning (`/byg-bim:viewer`). Rør ikke det gemte link.

## Aldrig

- Aldrig læse `model.json` eller en `--single`-side ind i chatten – hverken filen eller den offentliggjorte udgave: de er flere MB base64.
- Aldrig rette i `out/phone/` i hånden eller lægge andet fra sagen på siden.
- Aldrig oprette en ny Artifact for en sag, der har et gemt link.
- Aldrig offentliggøre et forslag som hovedmodel: kopien er altid `model.yaml`.
