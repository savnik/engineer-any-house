---
byg-bim: minor
---
BIM: hurtige iterationer og flere chats på samme model. `bim.py apply` laver en lille rettelse i ét kald (rebase, byg, tjek, flet), `bim.py rebase` flytter et forslag op på den nuværende hovedmodel, og fletninger er beskyttet af en lås. Ny lokal 3D-visning `bim.py serve <sagsmappe>/bim`, der opdateres live, når en chat ændrer modellen eller et forslag; klik på et element vælger det, og `bim.py selection` viser valget, så Claude kan arbejde på "den valgte væg". `/byg-bim:viewer` starter visningen fra en chat. Review viser forslagets ændringer i 3D, og Approve (efter Review) fletter forslaget ind.
