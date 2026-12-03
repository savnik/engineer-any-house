---
name: doctor
description: Tjek uden at ændre noget, om byg-pluginsene er klar – Python, installerede plugins og versioner, hooks, kontroltilstand, BIM- og FEM-miljø og sagsmappe. Bruges, når en hook ikke reagerer, et værktøj ikke starter, eller en opdatering ikke ser ud til at være slået igennem.
argument-hint: "[sti til byg-cases]"
disable-model-invocation: true
---

Kør tjekket, og vis tabellen uændret: $ARGUMENTS

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/doctor/scripts/doctor.py"            # eller: … doctor.py --case-dir <sti til byg-cases>
```

1. **Kun læsning.** Installér, opdatér eller ret ikke noget, kør ikke `setup`, og nulstil ikke kontroltilstanden. Tjekket viser, hvad der er galt; brugeren vælger, hvad der skal gøres.
2. Vis scriptets tabel og dets konklusion (`KLAR`, `KLAR MED ADVARSLER`, `IKKE BEKRÆFTET` eller `IKKE KLAR`) ordret. Skriv ikke "klar" om en række, der er `blokeret` eller `ikke kontrolleret`, og gentag konklusionens "Ikke kontrolleret: …", når den står der.
3. Nævn derefter kort det næste skridt for hver række, der ikke er `klar`, i den rækkefølge de blokerer: først `blokeret`, så `advarsel`. Næste skridt står i rækkens sidste kolonne.
4. Kan scriptet ikke køre (fx `python3` mangler), så sig det som fundet: uden `python3` kører ingen af byg-hooksene, og kontrolloopet håndhæves ikke.
