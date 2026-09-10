# HORECA Concurrentie-analyse

Een lokale Flask-applicatie voor een aspirant-HORECA-ondernemer om de concurrentie
rond een potentiële locatie te analyseren, met behulp van OpenStreetMap-data
(Nominatim + Overpass) en een automatisch gegenereerd Quarto PDF-rapport.

## Functionaliteit

- Adres invoeren en categorie kiezen (café, restaurant, hotel)
- Zoekt vergelijkbare zaken binnen 1 km via de Overpass API
- Toont de 5 dichtstbijzijnde zaken met naam, type, website en afstand
- Genereert een regelgebaseerde, transparante concurrentiebeoordeling
- Exporteert een PDF-rapport via Quarto/Typst met alle bevindingen
- **Optioneel:** genereert een korte, AI-gegenereerde interpretatie (via Azure
  OpenAI / GPT-5.6-luna) bovenop de regelgebaseerde conclusie, duidelijk
  gelabeld als "AI-assisted"

## Stack

- Python / Flask
- OpenStreetMap: Nominatim (geocoding) en Overpass (venue-data)
- Quarto + Typst voor PDF-rapportage
- Azure OpenAI (GPT-5.6-luna) voor de optionele AI-narratieve tekst

## Lokaal draaien

```bash
python3 -m venv venv
source venv/bin/activate
pip install flask requests
python3 app.py
```

Open daarna `http://127.0.0.1:5050` in je browser.

Voor de optionele AI-narratieve tekst moeten de volgende environment variables
ingesteld zijn (bijv. in `~/.zprofile`):

```bash
export AZURE_OPENAI_BASE_URL="..."
export AZURE_OPENAI_API_KEY="..."
```

Zonder deze variables werkt de rest van de app gewoon door; de AI-sectie wordt
dan simpelweg overgeslagen.

## Reflectie

**Wat werkte goed?**
De basisopzet met Flask, Nominatim en Overpass viel me eigenlijk mee: zodra de
mapstructuur (`app.py`, `templates/index.html`) goed stond, werkte de geocoding
en de zoekopdracht bij de eerste poging al vrijwel meteen. Ook de regelgebaseerde
concurrentiebeoordeling was met wat begeleiding snel op te zetten, omdat de logica
zelf simpel en transparant is.

**Wat werkte eerst niet?**
Een paar dingen liepen niet meteen goed:
- Een `IndentationError` in `app.py` doordat er bij het handmatig samenvoegen van
  codestukken een `if`-blok verkeerd was ingesprongen.
- Een `SyntaxError` doordat een ontbrekende komma tussen argumenten in de
  `render_template(...)`-aanroep stond.
- Het Quarto PDF-rapport faalde in eerste instantie met een Typst-foutmelding
  (`color string contains non-hexadecimal letters`) door een incompatibiliteit
  tussen deze Quarto-versie en de standaard linkkleur-instelling.
- De Overpass API gaf af en toe een `504 Gateway Timeout`, omdat het een gratis,
  publieke server is die soms overbelast raakt.
- Bij de optionele AI-narratieve uitbreiding gaf de Azure-deployment van
  GPT-5.6-luna twee opeenvolgende `400 Bad Request`-fouten: eerst omdat de
  parameter `max_tokens` niet ondersteund werd (moest `max_completion_tokens`
  zijn), en daarna omdat `temperature` alleen de standaardwaarde (1) accepteert
  bij dit model.

**Welk probleem heb je opgelost door te itereren met je coding harness?**
De Typst/Quarto-linkcolor-fout was het lastigst binnen de kernopdracht: de eerste
fix (`colorlinks: false`) loste het niet volledig op, pas door ook expliciet een
geldige hex-kleur (`linkcolor: "000000"`, `urlcolor: "000000"`) op te geven in de
YAML-header van het `.qmd`-bestand werkte de PDF-generatie stabiel.

Bij de optionele AI-uitbreiding was het itereren nog directer zichtbaar: door de
`except`-blokken tijdelijk uit te breiden zodat de volledige Azure-foutmelding
(`response.text`) werd geprint, kon ik in twee stappen precies zien welke
parameter het model niet accepteerde, in plaats van te gokken naar de oorzaak.
Dit liet goed zien hoe belangrijk het is om de exacte foutmelding te lezen in
plaats van alleen de eerste voor de hand liggende oplossing te proberen.

**Wat begrijp je nog niet / wil je bespreken in de workshop?**
Ik heb geprobeerd Claude Code te koppelen aan de door de opleiding aangeboden
Azure OpenAI-resource (GPT-5.6-luna), maar dit bleek niet direct te werken omdat
Claude Code standaard het Anthropic-API-formaat verwacht, terwijl de Azure-resource
een OpenAI-compatible endpoint is. Ik zou graag in de workshop bespreken hoe je
deze twee formaten het beste aan elkaar koppelt (bijvoorbeeld via een proxy), en
of er een eenvoudigere manier is om dit te doen.