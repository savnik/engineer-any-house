---
byg-bim: minor
---
Døre kan få et rigtigt glasfelt: `glas: {bredde, hoejde, underkant}` på en dørtype (eller som overstyring på den enkelte dør, `glas: false` = massivt blad) bygger dørbladet med et hul og en gennemsigtig rude i samme glasstil som vinduer, så man kan se gennem døren i IFC-viseren, og facade og 3D viser ruden. Døren er stadig én IfcDoor med uændrede mål, slag og placering, og `Pset_DoorCommon.GlazingAreaFraction` sættes. Ruden skal ligge inden for dørbladet (SPEC-FEJL ellers). Vinduesfelterne `felter` og `ramme` på en dørtype blev før ignoreret i stilhed og er nu en SPEC-FEJL. Modeller uden `glas` bygges uændret.
