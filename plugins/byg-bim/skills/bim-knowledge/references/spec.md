# Modelspec (model.yaml) – format

Én YAML-fil beskriver hele modellen. `bim.py build` validerer alt først og viser **alle** fejl med sti til feltet (fx `aabninger.S-V3.vaeg 'S-YV.5' findes ikke – mente du S-YV.1 … S-YV.4?`). Skabelon: `assets/example/model.yaml` (murermesterhus med kælder, stue og tagetage).

## Konventioner
- **Længder i mm, vinkler i grader.** Lokale akser: x langs (gade)facaden, y vinkelret. Origo i et ydervægshjørne.
- **z er relativ til etagens gulv.** Etagernes `kote` er relativ til ±0 = færdigt gulv i stueetagen.
- **Id'er** er unikke på tværs af alle sektioner. Brug korte, sigende id'er med etagepræfiks: `K-YV`, `S-IV2`, `S-V3`, `K.01`.
- **Kilde på alt:** `kilde` D (dokument/tegning) · M (målt) · F (foto) · B (bygherre) · K (godkendt fagnotat) · A (antagelse). Tekst må følge efter bogstavet (`"D 1937-plan"`). `ref` er dokument/side/mål-id, og `usikkerhed` er i mm. `standard: {kilde: A, status: eksisterende}` gælder, hvor intet er angivet. Undgå derfor at lade standarden dække over reelle kilder.
- **Blandet kildegrundlag** (fx placering fra tegningen, højde antaget): `kilde` er den svageste kilde for de mål, der har betydning for formålet. `ref` angiver hvert måls kilde, fx `kilde: D, ref: "K1 M3 (plan); højde A – projektgrundlag"`. Er højden afgørende (snit, mængder), så brug `kilde: A`.
- **Fælles felter på alle elementer:** `id`, `navn`, `etage` (ikke på åbninger og systemer), `status` (eksisterende|ny|nedrives|midlertidig), `kilde`, `ref`, `usikkerhed`, `fakta` (ejendomskort-id'er, fx `[E-F-07]`), `note`, `beskrivelse`, `egenskaber` (`{Pset_X: {...}}` eller egne `Byg_X: {...}` – aldrig egne sæt, der starter med "Pset"), `klassifikation` (`{system: BIM7AA, kode: "...", navn: "..."}`).

## model, standard, materialer
```yaml
model:
  navn: Eksempelvej 1           # påkrævet; indgår i stabile GlobalId'er – omdøb ikke senere
  schema: IFC4                   # IFC4 (standard) | IFC4X3
  adresse: {vej: …, postnr: "2800", by: …}
  bygning: {navn: Hus, opfoerelsesaar: 1938, anvendelse: Fritliggende enfamiliehus, fredet: false}
  geo: {oest: 721234.5, nord: 6187654.3, kote: 35.73, x_retning: 100}   # EPSG:25832 for origo, DVR90-kote for ±0,
                                 # x_retning = kompasretning af lokal +x (grader fra nord med uret)
                                 # hoejdesystem (valgfri, standard "DVR90"): angiv fx "DNN" eller "lokalt, datum ukendt",
                                 # når kote ikke er DVR90 → VerticalDatum $ og systemet står i IfcProjectedCRS.Description
  kontrol: {areal: {K: 110, S: 110}, tolerance: 0.05}   # BBR-arealer (brutto m² pr. etage-id) til tjek
standard: {kilde: A, status: eksisterende}
materialer: {tegl: {kategori: brick, farve: [0.70, 0.36, 0.26]}}   # valgfrit – kendte ord får farve og kategori selv
```
**Materialer og farver.** `materialer.<navn>` har felterne `kategori`, `farve` (`[r, g, b]` med værdier 0–1 – ikke 0–255 som på systemer) og `gennemsigtighed` (0–1). Et element med et materiale, der har `farve`, vises i den farve i IFC-filen, i glTF-eksporten (og dermed i begge 3D-visere) og i tegningerne – også installationer, rør og `generisk`. Rækkefølgen er:
1. Materialets angivne farve (`materialer.<navn>.farve`) på elementets `materiale` – på vægge, dæk og tage typens første lag.
2. Systemets farve på rør, kanaler og kabler (`systemer[].farve`, ellers artens farve) og klassens farve på installationer (lys grå).
3. Farven fra kendte ord i materialenavnet (tegl, beton, træ, stål …), ellers grå.

Vinduer, døre og rum har faste klassefarver. Et rør med et farvet materiale mister altså systemfarven: angiv kun `farve` på materialer, der skal ses i deres egen farve (fx et matsort røgrør eller et rødt kabinet). Der er ingen farve pr. element: skal to dele af samme apparat have hver sin farve, modelleres de som hver sit element med hver sit materiale. Status (ny, nedrives, midlertidig) vises ikke med farve i IFC og glTF; i planer, snit, facader og 3D-billeder fra `draw` dækker statusfarven stadig hele elementet uanset materiale.

## typer
```yaml
typer:
  YV-hulmur: {klasse: vaeg, navn: Ydervæg hulmur 300, lag: [[tegl, 108], [mineraluld, 84], [tegl, 108]],
              ude: true, baerende: true, u: 0.55}
  BJL:       {klasse: daek, navn: Træbjælkelag, lag: [[træ gulv, 25], [træbjælker, 200], [puds på rør, 25]]}
  TAG:       {klasse: tag, lag: [[tagsten, 50], [lægter, 50], [spær, 150]]}
  V1:        {klasse: vindue, bredde: 1180, hoejde: 1300, felter: 2, ramme: 100}
  D1:        {klasse: doer, bredde: 825, hoejde: 2040, betjening: enkelt}   # enkelt | dobbelt | skyde
  D-GLAS:    {klasse: doer, bredde: 1000, hoejde: 2070, glas: {bredde: 727, hoejde: 1818, underkant: 166}}
```
- **Lagrækkefølge:** ydervægge udefra og ind (gælder i lukkede løkker og ved `yderside`/`inderside`). Åbne vægge med venstre/højre-justering: fra højre mod venstre set i tegneretningen, og `vend_lag: true` vender. Dæk listes ovenfra og ned, tage udefra (tagbelægning) og ind.
- **Vinduer:** `felter` (antal fag, 1–3) og `ramme` (karmdybde i mm, standard 100). De to felter gælder kun vinduer og er en SPEC-FEJL på en dørtype.
- **Døre med glasfelt:** `glas: {bredde, hoejde, underkant}` (mm) giver dørbladet et hul med en gennemsigtig rude i (samme glasstil som vinduer), så man kan se gennem døren i IFC-viseren, og facade og 3D viser ruden. `bredde` og `hoejde` er rudens synlige mål. Ruden centreres altid i dørens bredde. `underkant` er afstanden fra dørens underkant til rudens underkant; uden `underkant` centreres ruden i dørens højde. Ruden skal ligge inden for dørbladet: mindst 83 mm fra dørens sider og overkant (karm 60 + fuge 3 + 20 ramme) og mindst 20 mm over dørens underkant, ellers SPEC-FEJL. Døren er stadig én IfcDoor med samme mål, slag og placering, og `Pset_DoorCommon.GlazingAreaFraction` sættes til rudens andel af dørens areal. Uden `glas` er dørbladet massivt. Modellér ikke ruden som et løst element (IfcPlate) oven på døren. Der er ét glasfelt pr. dør, også ved `betjening: dobbelt`.
- Tykkelsen er summen af lagene. Øvrige felter: `ude` (IsExternal), `baerende` (LoadBearing), `u` (ThermalTransmittance), `brand` (FireRating), `predefined`, `egenskaber`, `klassifikation`.

## etager
```yaml
etager:
  - {id: K, navn: Kælder, kote: -2400, fri_hoejde: 2100}
  - {id: S, navn: Stueetage, kote: 0, fri_hoejde: 2600}
  - {id: "1", navn: Tagetage, kote: 2900}            # tal-id'er i anførselstegn
```
`hoejde` er som standard afstanden til næste etage (sidste etage: 2500). Rum bruger `fri_hoejde`.

## vaegge
```yaml
  - {id: S-YV, etage: S, type: YV-hulmur, punkter: [[0,0],[10000,0],[10000,8500],[0,8500]], lukket: true,
     justering: yderside, kilde: D, ref: "K1 M1, M9"}
  - {id: S-IV1, etage: S, type: IV-mur, punkter: [[5000, 300], [5000, 8200]]}     # midt (standard)
  - {id: T-YV, etage: "1", type: GAVL, punkter: […], lukket: true, justering: yderside, hoejde: 6000, til_tag: TAG1}
```
- **Segmenter:** en polylinje med n segmenter giver vægge `<id>.1 … <id>.n`. Segment i går fra punkt i til punkt i+1, og i en lukket løkke går det sidste tilbage til punkt 1. Ét segment beholder sit id.
- **justering:** `yderside`/`inderside` betyder, at punkterne ligger på væggens yderside/inderside. Brug dem til ydervægge, også åbne (bygningens midte er "inde"). Ellers `midt`, `venstre` eller `hoejre` set i tegneretningen. Venstre/højre forveksles let, så foretræk yderside/inderside.
- **Samlinger** dannes automatisk: hjørner og T-samlinger trimmes (ydervæg > tykkere > først i spec). Indervægge må gerne tegnes til ydervæggens akse eller inderside.
- **hoejde:** standard for ydervægge er etagehøjden. Andre vægge går op til undersiden af næste etages gulvdæk. `bund` løfter foden. `til_tag: <tag-id>` klipper toppen efter tagets underside (gavle, murkrone, skunkvægge).

## aabninger
```yaml
  - {id: S-V1, vaeg: S-YV.1, type: V1, afstand: 1200, brystning: 850, kilde: D, ref: "K1 M2"}
  - {id: S-D0, vaeg: S-YV.1, type: D2, afstand: 4000, slaar_mod: inde, haengsel: slut}
  - {id: K-HUL1, vaeg: K-IV1, type: hul, afstand: 500, bredde: 900, hoejde: 2000, brystning: 0}
```
- `afstand` måles fra vægsegmentets **startpunkt** til åbningens nærmeste kant, langs segmentet. Ved yderside-løkker er det ydersidens hjørne.
- `brystning` er underkanten over etagegulvet (døre: 0). `bredde`/`hoejde` overstyrer typen og er påkrævet for `hul`.
- Døre: `slaar_mod` er den side, bladet slår mod: `inde`/`ude` (ydervægsløkker) eller `venstre`/`hoejre` (set i væggens tegneretning). `haengsel: start|slut` angiver, hvilken ende af åbningen hængslet sidder i.
- Døre: `glas: {bredde, hoejde, underkant}` på den enkelte dør erstatter typens glasfelt helt (se typer), og `glas: false` giver netop den dør et massivt blad. Overstyrer døren `bredde`/`hoejde`, placeres typens rude i dørens egne mål og skal også passe dér.
- Vinduer: `placering: ude|midt|inde` i vægtykkelsen (standard ude i ydervægge).

## daek
```yaml
  - {id: S-GULV, etage: S, type: BJL, omrids: {fra_vaegge: K-YV, kant: inderside},
     huller: [[[5100,5600],[6000,5600],[6000,8200],[5100,8200]]]}       # trappehul, skorstenshul
  - {id: K-GULV, etage: K, type: KG, omrids: [[300,300],[9700,300],[9700,8200],[300,8200]], art: bund}
```
`top` er oversiden relativt til etagegulvet (standard 0), og dækket går nedad. `art` er gulv|loft|bund|tag. Uden type skal `tykkelse` angives. `fra_vaegge` henviser til en lukket vægløkkes id. Etagedæk ligger typisk inden for kældervæggenes inderside.

## tage
```yaml
  - {id: TAG1, etage: "1", form: sadeltag, omrids: [0, 0, 10000, 8500], rygning: x, haeldning: 45,
     tagfod: 400, udhaeng: 400, udhaeng_gavl: 150, type: TAG,
     spaer: {afstand: 900, b: 50, hanebaand: 2300, vindbaand: {b: 100, t: 25}}}
```
`form` er sadeltag|valmtag|pulttag (`hoej_side: x+|x-|y+|y-`)|fladt. `omrids` er rektanglet ved facadernes yderside. `tagfod` er højden af tagfladens underside ved facadelinjen, relativt til etagegulvet. Tagfladerne bliver IfcSlab (ROOF) samlet i en IfcRoof og er skåret lodret ved kip, grat, tagfod og gavl. Kviste og sammensatte tage laves med `generisk` (se mønstre).

`spaer` (valgfri) danner spærene som IfcMember (RAFTER) i hver skrå tagflade, samlet i IfcRoof sammen med tagfladerne. Spærene ligger i tagfladens nederste lag med højst `afstand` mellem centrene (standard 900). `b` er bredden (standard 50). `h` er som standard tykkelsen af typens lag med navnet spær, ellers 150. `materiale` er som standard træ. Om ovenlys og skorstene (`generisk` med klasse IfcChimney) sættes der spær på begge sider og veksler (Tag `TAG1.side1.V01`) over og under. `hanebaand` er overkanten af hanebåndene over etagegulvet. Det gælder kun sadeltag, og der sættes et hanebånd (COLLAR) ved hvert spærpar, der når den højde inden for omridset og uden om skorstenen. `vindbaand` (true eller `{b, t}`, standard 100 × 25) sætter to vindbånd (BRACE, Tag `TAG1.side1.W01`) under spærene i hver skrå tagflade. De går i 45° mellem murrem og kip fra hver gavl ind mod midten, inden for omridset. Hvert vindbånd tager den første rute fri af ovenlys og skorsten (fra hjørnet ved tagfoden, fra hjørnet ved kippen, derefter én spærafstand længere inde ad gangen) og afbrydes kun ved åbningerne, hvis ingen rute er fri. `check` melder ikke spær, hanebånd og vindbånd mod tagflader i samme tag som kollision.

## ovenlys
```yaml
  - {id: T-OV1, tag: TAG1, type: OV1, punkt: [2500, 2600]}            # type med klasse vindue
  - {id: T-OV2, tag: TAG1, type: OV1, punkt: [7500, 5900], flade: side2, bredde: 780, hoejde: 1180}
```
Tagvinduer (IfcWindow i et hul i tagfladen, vinkelret på den). `punkt` er vinduets midte i plan, `bredde` løber langs tagfoden og `hoejde` op ad tagfladen (standard fra typen). Tagfladen findes ud fra punktet; `flade` vælger en bestemt flade. Det er en fejl, hvis punktet ikke ligger på en tagflade, eller hvis vinduet går ud over den. Ovenlyset arver tagets etage.

## trapper (lige løb)
```yaml
  - {id: TR-K, etage: K, start: [5550, 5300], retning: 90, bredde: 800, stigninger: 13, grund: 220}
```
`start` er midten af nederste trins forkant, og `retning` er løbsretningen (0 = +x, 90 = +y). `stigning` er som standard etagehøjde / stigninger. Kvartsvingstrapper modelleres som to lige løb plus repos (`generisk`, IfcSlab LANDING), eller som én trappe med note.

## soejler og bjaelker
```yaml
  - {id: K-S1, etage: K, punkt: [2500, 4250], profil: {form: rhs, b: 100, h: 60, t: 5}, materiale: stål}
  - {id: K-B1, etage: K, fra: [300, 4250, 2150], til: [5000, 4250, 2150], profil: {form: i, h: 160, b: 74, tw: 6.3, tf: 9.5},
     kant: top, materiale: stål}
```
Profiler: `rekt` b h · `rhs` b h t · `i` h b tw tf · `rund` d · `roer` d t · `l` h b t. Søjlens højde er som standard op til undersiden af næste dæk. For bjælker er z i `fra`/`til` overkanten (`kant: top`), så den skal ligge under dækket.

## rum
```yaml
  - {id: S.01, etage: S, navn: Stue, punkt: [2500, 2000]}            # omrids findes fra væggene
  - {id: S.04, etage: S, navn: Køkken-alrum, punkt: [7000, 6000], afgraensning: [[[5000, 4200], [5000, 8200]]]}
  - {id: T.01, etage: "1", navn: Værelse, punkt: [5000, 4250], til_tag: TAG1}
```
Punktet skal ligge inde i et lukket rum (døråbninger lukkes ved væglinjen). `afgraensning` er virtuelle skillelinjer i åbne planløsninger. Alternativt kan `omrids` angives. IfcSpace får Name = id og LongName = navn, og nettoarealet beregnes.

## systemer, installationer, roer
```yaml
systemer:
  - {id: CV-F, navn: Centralvarme fremløb, art: varme}   # varme|brugsvand_koldt|brugsvand_varmt|afloeb|regnvand|ventilation|el|belysning|gas|andet
  - {id: CV-R, navn: Centralvarme retur, art: varme, farve: [130, 40, 160]}   # farve [r, g, b] 0–255 overstyrer artens farve
installationer:
  - {id: KEDEL, etage: K, art: pillefyr, punkt: [1500, 1200, 0], geometri: {kasse: [600, 700, 1300]}, system: CV-F,
     producent: …, model: …, kilde: F, ref: "typeskilt"}
  - {id: VVB, etage: K, art: beholder, punkt: [8500, 1000, 0], geometri: {cylinder: [520, 900]}}
roer:
  - {id: R-CV1, etage: K, system: CV-F, punkter: [[1500,850,1400],[1500,400,1400],[1500,400,2300]], diameter: 22, materiale: kobber}
```
`punkt` er bundens midtpunkt (z relativt til etagegulvet), og `rotation` drejer om lodret akse. Rør bliver IfcPipeSegment pr. segment med forbundne porte (`art: kanal` giver IfcDuctSegment) og får systemets farve. Eksempelhuset i `assets/example/model.yaml` har en komplet VVS-installation (centralvarme med fremløb og retur, radiatorer, varmtvandsbeholder, koldt og varmt brugsvand og spildevand til brønd) og el-installation (kabelskab, tavle med RCD'er og SPD, ti grupper med kabler, lamper, afbrydere, stikkontakter og apparater), der kan bruges som skabelon. Modellér kun installationer fra godkendte fagnotater eller fotos/typeskilte.

**El.** Tavlen er en installation med `art: tavle` og eget system (fx `EL`); hver gruppe er et system med `under: EL` (IfcDistributionCircuit aggregeret under tavlens IfcDistributionSystem) og gruppedata i `el` i samme format som el.py's tavlefil (`nr`, `sikring`, `kurve`, `icn`, `fase` L1|L2|L3|L1L2L3, `kabel`, `ledere`, `tvaersnit`, `isolering`, `metode`, `last`, `rcd`, `anvendelse`). Tavlens udstyr (måler, hovedafbryder, SPD, RCD'er, automatsikringer) er installationer med `del_af: TAVLE` – de aggregeres under tavlen i stedet for etagen. `el` på systemer og installationer skrives til egenskabssættet Byg_El (gruppenummeret også til Pset_DistributionSystemCommon.Reference). Kabler er `roer` med `art: kabel` (IfcCableSegment med længde i Qto_CableSegmentBaseQuantities), punkterne er kabelføringen fra tavlen. Lamper, afbrydere, stikkontakter og apparater får gruppens `system`; IP-klasse som `egenskaber: {Pset_ElectricalDeviceCommon: {IP_Code: IP44}}`.
```yaml
systemer:
  - {id: EL, navn: El-installation, art: el}
  - {id: GR4, navn: Gruppe 4 – komfur, art: el, under: EL,
     el: {nr: 4, sikring: 16, kurve: B, fase: L1L2L3, kabel: NOIKLX, ledere: 5, tvaersnit: 2.5, isolering: xlpe, metode: [C], rcd: RCD2}}
installationer:
  - {id: TAVLE, etage: K, art: tavle, system: EL, punkt: [800, 320, 1200], el: {system: TT, forsikring: 35}}
  - {id: RCD2, etage: K, art: fejlstroemsafbryder, del_af: TAVLE, punkt: [850, 320, 1500], el: {type: A, ma: 30, in: 40, poler: 4}}
roer:
  - {id: K-GR4, etage: S, system: GR4, art: kabel, punkter: [[800,320,1500],[800,320,2900],[6800,7800,2900]], diameter: 12}
```
`bim.py panel model.yaml [--tavle TAVLE] --out panel.json` skriver tavlen i el.py's format: grupperne (systemer under tavlens system) med længde målt langs kablerne (længste rute fra tavlen, rundet op til hele meter, medmindre `el.laengde` er givet), RCD'erne, tavlens udstyr, kabelskab og stikledning og hvad hver gruppe forsyner. Kør derefter `el.py panel panel.json` (kontrol) og `diagram.py panel.json` (tavlediagram) fra byg-electrical.

**art → IFC:** kedel/pillefyr IfcBoiler · fjernvarmeunit/varmeveksler IfcHeatExchanger · varmepumpe IfcUnitaryEquipment · beholder/buffertank IfcTank STORAGE · ekspansionsbeholder IfcTank EXPANSION · radiator/konvektor IfcSpaceHeater · fordeler IfcPipeFitting · pumpe/draenpumpe IfcPump · ventil/blandeventil/sikkerhedsventil/kontraventil IfcValve · vandmaaler/energimaaler IfcFlowMeter · wc/haandvask/koekkenvask/bruser/badekar IfcSanitaryTerminal · gulvafloeb IfcWasteTerminal · broend IfcDistributionChamberElement · tavle/kabelskab IfcElectricDistributionBoard · stikkontakt IfcOutlet POWEROUTLET · kraftstik IfcOutlet POWEROUTLET · data IfcOutlet DATAOUTLET · elbillader IfcOutlet · lampe IfcLightFixture · afbryder/dimmer/hovedafbryder IfcSwitchingDevice · pir IfcSensor MOVEMENTSENSOR · sikring/automatsikring/fejlstroemsafbryder/overspaendingsbeskyttelse IfcProtectiveDevice · elmaaler IfcFlowMeter ENERGYMETER · komfur/opvaskemaskine/vaskemaskine/toerretumbler/koeleskab IfcElectricAppliance · ventilationsaggregat IfcUnitaryEquipment · ventilator IfcFan · luftventil/emhaette IfcAirTerminal · solcellepanel IfcSolarDevice · skorsten IfcChimney. Ellers: `klasse: IfcXxx` og `predefined`.

**El-punkter (el-plan):** stikkontakt, kraftstik, data, lampe, afbryder, pir og tavle får egenskabssættet `Byg_El`. Felterne er:
- `lysgruppe` er den lysgruppe, som en lampe, PIR eller afbryder hører til. En afbryder med to grupper (`[S01-A, S01-B]`) er en kroneafbryder; andre punkter må kun have én gruppe.
- `kreds` er gruppen/kredsen i tavlen.
- `dimmer: true` markerer et dæmpbart punkt.

`geometri` kan udelades for el-punkter (standard: lille boks; lampe: cylinder). `punkt` z er højden over gulv. `bim.py elplan` tæller stikkontakter pr. rum mod § 57 og udleder afbrydertypen pr. lysgruppe ud fra antallet af betjeningssteder:
- 1 sted giver 1-polet.
- 2 steder giver korrespondance.
- 3 eller flere giver korrespondance + krydsafbrydere.

## generisk (nødudgang med rigtig klasse)
```yaml
  - {id: SKORSTEN, etage: K, klasse: IfcChimney, profil: [[4300,3400],[4800,3400],[4800,3900],[4300,3900]], bund: 0, hoejde: 10500,
     materiale: tegl}
  - {id: KVIST-TAG, etage: "1", klasse: IfcSlab, predefined: ROOF, profil: [[0,0],[2000,0],[2000,1500],[0,1500]],
     origo: [4000, 7600, 2600], x_akse: [1, 0, 0], z_akse: [0, -0.26, 0.97], dybde: 150}
```
Et profil i et lokalt plan (`origo`, `x_akse`, `z_akse` = ekstruderingsretning) ekstruderes `dybde`. Standard er lodret ekstrudering fra z = `bund`. Alternativt `mesh: {punkter: [[x,y,z]…], flader: [[0,1,2,3]…]}`. Brug altid den rigtige IFC-klasse. Proxy kun, når ingen klasse passer, og så med `navn`/ObjectType.

## grupper (synlighed pr. fag – vis/skjul i viewer)
`build` lægger altid hvert element i præcis én fag-IfcGroup (ObjectType "Disciplin"); etager og rumlig struktur er uændret. Standard: BYGNING, TAG, RUM, INVENTAR, VVS (under: VVS-BV, VVS-VARME, VVS-GAS), KLOAK, VENTILATION, EL, OEVRIGE – efter systemets art, installationens art og ellers IFC-klassen. Et element med `system` følger systemets gruppe. `grupper:` i spec'en tilføjer/omdøber grupper og flytter elementer med glob på id (første match vinder):
```yaml
grupper:
  - {id: TAG, navn: Tag og tagkonstruktion, omfatter: [TAG*, 1-SP-*]}
  - {id: VVS-KEDEL, navn: VVS – kedel og fordelere, under: VVS, omfatter: [VARME-KEDEL, CV-SPF]}
```
Felter: `id`, `navn`, `under` (overgruppe, standard eller egen), `omfatter` (globs på element- eller system-id), `beskrivelse`. En glob uden træf giver ADVARSEL. I Bonsai: Scene › Grouping and Filtering › Groups (øje/HIDE/ISOLATE virker rekursivt). Præsentationslag (IfcPresentationLayer) bruges ikke – Bonsai 0.9 viser dem ikke som lag.

## Hovedmodel og forslag (én source of truth)
`bim/model.yaml` er **hovedmodellen** – det eneste sted, husets data står. Den rettes aldrig direkte. Hver ændring (en leverance, en ny radiator, en renoveringsvariant) laves i en **forslagsfil** oven på den og flettes først ind, når den er godkendt:
```
bim.py propose bim/model.yaml bim-14          → bim/proposals/bim-14.yaml (basis + basis_sha256)
bim.py build bim/proposals/bim-14.yaml            → byg, tjek, tegn og sammenlign forslaget
bim.py merge bim/proposals/bim-14.yaml --dry-run   → hvad ændres i hovedmodellen
bim.py merge bim/proposals/bim-14.yaml --note "bim/14 godkendt"
bim.py propose bim/model.yaml plumbing-2 --out ../<hovedsag>--plumbing/bim/proposals   → forslag i en branch-sag (basis relativ)
bim.py rebase bim/proposals/bim-14.yaml             → forslaget op på den nuværende hovedmodel (stopper ved konflikt)
bim.py apply bim/proposals/lille-rettelse.yaml      → hurtig rettelse: rebase, byg, tjek og flet i ét kald
```
Forslaget indeholder kun det, der ændres – samme regler som projektversionen nedenfor, plus `slet: [id, …]` (fjern et element helt, fx en modelfejl) og `felt: null` (fjern et felt). Topsektioner, der er mappinger (`typer`, `vvs`, `model` …), flettes rekursivt: `typer: {KYV: {beskrivelse: …}}` ændrer kun beskrivelsen, og `vvs: {produkter: {maaler: {ref: …}}}` kun den ene nøgle. Lister og elementfelter (fx `egenskaber` på en væg) erstattes som helhed. `merge` skriver kun de berørte elementer og nøgler om, også inde i undermappinger i blokform (kommentarer og alle andre linjer står urørt; har forslaget kommentarer lige over en nøgle, erstatter de hovedmodellens), kontrollerer, at resultatet giver præcis den model, forslaget gav, og at den validerer, gemmer versionen før og efter i `bim/history/`, flytter forslaget til `bim/history/proposals/` og logger i `bim/history/merge-log.md`. Er hovedmodellen ændret, siden forslaget blev oprettet, stopper `merge`, hvis de samme elementer er ændret begge steder (konflikt) – opdatér forslaget, og lad kontrollen se det igen. Lav aldrig kopier eller snapshots af hovedmodellen ved siden af den.

**Flere chats på samme model:** hver chat har sit eget forslag. `merge` (og `rebase`) holder en lås (`history/.merge.lock`), så to fletninger aldrig læser den samme hovedmodel og overskriver hinanden; den anden venter op til 2 minutter. Er hovedmodellen flettet videre, mens et forslag var under arbejde, så flytter `rebase` forslaget op på den nye version, når ingen af dets elementer er ændret i mellemtiden. Ved konflikt viser den elementerne; ret forslaget mod hovedmodellen, og kør `rebase --force`. `apply` (hurtig rettelse) gør rebase, byg, tjek og flet i ét kald og fletter kun, når forslaget bygger uden fejl, og `check` ikke giver fejl, som hovedmodellen ikke allerede har. Hvornår den hurtige vej må bruges: `SKILL.md`, "Hurtige rettelser og parallelle chats".

## Ejendomskort fra hovedmodellen (husets fakta)
Husets fakta (ejendomskortets E-id'er, åbne spørgsmål og erstattede oplysninger) kan ligge i hovedmodellen, så de også står ét sted. Ejendomskortet `byg-cases/properties/<id>.md` er så **afledt** og rettes aldrig i hånden.
```yaml
ejendomskort:
  fil: ../../properties/<property-id>.md   # relativ til model.yaml
  titel: Ejendomskort – <property-id>
  indledning: ['**Opdateret:** …', …]        # linjerne mellem titel og første afsnit
  afsnit:
    - {id: faelles, titel: Fælles (alle fag), kolonner: [[ID, id], [Emne, emne], [Værdi, vaerdi], [Dato, dato], [Kilde, kilde]]}
fakta:
  - {id: E-F-01, afsnit: faelles, emne: Opført, vaerdi: '1934', dato: '2026-09-01', kilde: BBR}
  - {id: E-F-08@2, afsnit: erstattede_oplysninger, tidligere: …, erstattet: '2026-10-14', grund: …}
```
- Én række pr. linje, ét unikt `id`. Står samme id flere gange i kortet (typisk under "Erstattede oplysninger"), får de ekstra rækker `<id>@2`, `<id>@3` …. Kortet viser kun delen før `@`.
- `fakta` flettes på id som de andre lister (ret felter, tilføj, `slet:`). `ejendomskort.afsnit` erstattes samlet.
- `merge` skriver kortet om, når `ejendomskort.fil` er sat. `bim.py property-card model.yaml --check` giver 1, hvis kortet er rettet i hånden.
- Første gang: `bim.py property-card model.yaml --import <kort.md>` → `proposals/property-card-import.yaml`. Den stopper, hvis kortet ikke kan gengives 1:1. Flet derefter forslaget.
- Elementfeltet `fakta: [E-…]` henviser fra et bygningselement til rækkerne.

## Renovering (projektversion oven på mastermodellen)
```yaml
basis: ../../2026-10-11-bim-eksempelvej-1/bim/model.yaml
model: {navn: Eksempelvej 1}             # samme navn → samme GlobalId'er for uændrede elementer
nedrives: [K-IV3, K-V2]                   # sættes til status nedrives
vaegge:
  - {id: K-YV-IS, etage: K, type: IS-100, punkter: […], status: ny, kilde: K, ref: "sag/murer/02"}
aabninger:
  - {id: K-V2, bredde: 1000}               # samme id: felterne overskrives
```
Elementer med samme id flettes felt for felt. Nye id'er tilføjes. Tegningerne viser NY i rødt og NEDRIVES gult stiplet. `nedrives` gælder hele elementer, ikke enkelte segmenter af en vægløkke (opdel løkken i basismodellen). Rum findes ud fra alle vægge, også dem der nedrives. Det fremtidige rum angives derfor med `omrids` eller `afgraensning` i projektspec'en.

## Mønstre
- **L-formet hus:** én lukket løkke med 6 punkter.
- **Kælder under terræn:** kældervægge som egen løkke på etage K, og kote fra tegning/BBR. Terræn er ikke nødvendigt for LOIN 2.
- **Kviste:** murede/lette kvistvægge på tagetagen (`til_tag` virker ikke for kvistens eget tag), kvisttaget som `generisk` IfcSlab ROOF og et hul i hovedtaget, der ikke modelleres (notér det i modelnotatet).
- **Udvendig kældertrappe:** `trapper` på etage K uden for ydervæggen og en `hul`-åbning/dør i ydervæggen.
- **Skorsten:** `generisk` IfcChimney fra kældergulv til over kip, med `huller` i etagedækkene.
