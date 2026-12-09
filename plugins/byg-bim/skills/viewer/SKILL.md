---
name: viewer
description: Start 3D-visningen af sagens BIM-model (bim.py serve) i baggrunden og giv adressen – klik vælger elementer til chatten, Review viser forslagets ændringer, og Approve fletter forslaget ind.
argument-hint: "[sag-id eller sti til sagsmappe/bim-mappe]"
disable-model-invocation: true
---

Start visningen for: $ARGUMENTS

1. Find bim-mappen (mappen med `model.yaml`):
   - Er der angivet en sti eller et sag-id, så brug `<sagsmappe>/bim` (eller stien selv, hvis den er bim-mappen). Et sag-id slås op i `byg-cases/`.
   - Ellers: den sag, chatten arbejder i (arbejdsmappen eller en sag, der allerede er nævnt i chatten). Er der ingen, så den senest ændrede `byg-cases/*/bim/model.yaml` (ikke `properties/` eller `archive/`).
   - Findes der ingen `model.yaml`, så sig det, og stop.
2. Start serveren i baggrunden (Bash med `run_in_background`), så chatten kan fortsætte:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/bim-knowledge/scripts/bim.py" serve <bim-mappe>
   ```
   Er `${CLAUDE_PLUGIN_ROOT}` ikke udfoldet, så find scriptet med Glob `**/bim-knowledge/scripts/bim.py` under `~/.claude/plugins/`. Kører visningen allerede for sagen, svarer kommandoen `VISNING kører allerede <url>` og slutter; ellers tager den den første ledige port fra 8765.
3. Læs de første linjer af outputtet, og giv brugeren adressen fra linjen `VISNING …` – kort:
   - Klik vælger (Ctrl/⌘-klik: flere), og Ctrl/⌘+C kopierer valget til chatten. "Den valgte væg" i chatten slås op med `bim.py selection <bim-mappe>`.
   - **Målebånd** (M): klik på to punkter (hjørne, kant eller flade) og få afstanden i mm.
   - Vælg et forslag i Model-listen: **Review** viser ændringerne mod hovedmodellen; **Approve** åbner Review først, og næste klik fletter forslaget ind.
   - Siden opdaterer selv, når modellen ændres. Serveren stopper, når sessionen lukkes.

Approve er brugerens egen godkendelse; brug den ikke på en leverance, der stadig er i kontrol-loopet (skill `bim-knowledge`, afsnittet om Review og Approve).
