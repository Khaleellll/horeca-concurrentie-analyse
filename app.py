from flask import Flask, render_template, request, send_file
import requests
import math
import subprocess
import os

app = Flask(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
HEADERS = {"User-Agent": "horeca-competitie-app (studieproject THUAS)"}

CATEGORY_MAP = {
    "cafe": "cafe",
    "restaurant": "restaurant",
    "hotel": "hotel"
}

RADIUS_METERS = 1000
REPORTS_DIR = "reports"


def geocode_address(address):
    params = {"q": address, "format": "json", "limit": 1}
    response = requests.get(NOMINATIM_URL, params=params, headers=HEADERS, timeout=10)
    response.raise_for_status()
    results = response.json()
    if not results:
        return None
    return {
        "lat": float(results[0]["lat"]),
        "lon": float(results[0]["lon"]),
        "display_name": results[0]["display_name"]
    }


def haversine_distance(lat1, lon1, lat2, lon2):
    R = 6371000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def search_overpass(lat, lon, amenity, radius=RADIUS_METERS):
    query = f"""
    [out:json][timeout:25];
    node["amenity"="{amenity}"](around:{radius},{lat},{lon});
    out body;
    """
    response = requests.post(OVERPASS_URL, data={"data": query}, headers=HEADERS, timeout=30)
    response.raise_for_status()
    data = response.json()

    results = []
    for element in data.get("elements", []):
        tags = element.get("tags", {})
        name = tags.get("name", "Naam onbekend")
        website = tags.get("website") or tags.get("contact:website")
        elem_lat = element.get("lat")
        elem_lon = element.get("lon")
        if elem_lat is None or elem_lon is None:
            continue
        distance = haversine_distance(lat, lon, elem_lat, elem_lon)
        results.append({
            "name": name,
            "type": amenity,
            "website": website,
            "distance": round(distance)
        })

    results.sort(key=lambda x: x["distance"])
    return results


def generate_competition_assessment(total_count, closest_distance, category):
    if total_count <= 1:
        level = "Lage"
    elif total_count <= 4:
        level = "Gemiddelde"
    else:
        level = "Hoge"

    text = (
        f"Indicatieve concurrentiebeoordeling: {level.lower()}. "
        f"De OpenStreetMap-zoekopdracht identificeerde {total_count} mapped {category} "
        f"binnen 1 km van de opgegeven locatie."
    )
    if closest_distance is not None:
        text += f" De dichtstbijzijnde mapped {category} bevindt zich op ongeveer {closest_distance} meter."
        if closest_distance < 250:
            text += " Let op: een directe concurrent bevindt zich zeer dichtbij (< 250 meter)."

    text += (
        " Valideer deze resultaten via lokaal veldonderzoek en een duidelijkere definitie "
        "van het beoogde concept voordat je een locatiebeslissing neemt."
    )
    return level, text

def generate_ai_narrative(total_count, closest_distance, category, radius, address):
    """Genereert een korte, AI-gegenereerde business-interpretatie via Azure OpenAI."""
    base_url = os.environ.get("AZURE_OPENAI_BASE_URL")
    api_key = os.environ.get("AZURE_OPENAI_API_KEY")

    if not base_url or not api_key:
        return None  # geen key ingesteld, sla deze stap gewoon over

    prompt = (
        f"Je bent een data-analist. Schrijf een korte, zakelijke interpretatie (2-3 zinnen, in het Nederlands) "
        f"voor een HORECA-ondernemer die overweegt een {category} te openen op adres: {address}. "
        f"Feiten: binnen een straal van {radius} meter zijn {total_count} vergelijkbare zaken gevonden. "
        f"De dichtstbijzijnde concurrent bevindt zich op {closest_distance if closest_distance is not None else 'onbekende'} meter. "
        f"Gebruik alleen deze cijfers, verzin geen aanvullende feiten."
    )

    try:
        response = requests.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": "gpt-5.6-luna",
                "messages": [{"role": "user", "content": prompt}],
                "max_completion_tokens": 150
            },
            timeout=20
        )
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"].strip()
    except requests.exceptions.HTTPError as e:
        print(f"AI-narratief HTTPError: {e}")
        print(f"Response body: {e.response.text}")
        return None
    except Exception as e:
        print(f"AI-narratief genereren mislukt: {e}")
        return None

def run_search(address, category):
    """Voert de volledige zoekopdracht uit en geeft alle relevante data terug."""
    location = geocode_address(address)
    if location is None:
        return None

    amenity = CATEGORY_MAP.get(category, "cafe")
    all_results = search_overpass(location["lat"], location["lon"], amenity)
    total_count = len(all_results)
    closest_distance = all_results[0]["distance"] if all_results else None
    establishments = all_results[:5]
    level, assessment_text = generate_competition_assessment(total_count, closest_distance, category)
    ai_narrative = generate_ai_narrative(total_count, closest_distance, category, RADIUS_METERS, address)

    return {
        "location": location,
        "establishments": establishments,
        "total_count": total_count,
        "closest_distance": closest_distance,
        "assessment_text": assessment_text,
        "category": category,
        "ai_narrative": ai_narrative
    }


def build_qmd(data, address):
    """Bouwt de inhoud van het .qmd-bestand op basis van de zoekresultaten."""
    establishments = data["establishments"]

    if establishments:
        table_rows = "\n".join(
            f"| {e['name']} | {e['type']} | {e['website'] or '—'} | {e['distance']} |"
            for e in establishments
        )
        table = (
            "| Naam | Type | Website | Afstand (m) |\n"
            "|---|---|---|---|\n"
            f"{table_rows}"
        )
    else:
        table = "*Geen zaken gevonden binnen de zoekstraal.*"

    closest_line = (
        f"- **Afstand dichtstbijzijnde concurrent:** {data['closest_distance']} meter\n"
        if data["closest_distance"] is not None else ""
    )

    qmd_content = f"""---
title: "HORECA Concurrentie-analyse"
format:
  pdf:
    pdf-engine: typst
    colorlinks: false
    linkcolor: "000000"
    urlcolor: "000000"
---
## Zoekgegevens

- **Adres:** {address}
- **Gevonden locatie:** {data['location']['display_name']}
- **Categorie:** {data['category']}
- **Zoekstraal:** {RADIUS_METERS} meter
- **Totaal aantal gevonden zaken:** {data['total_count']}
{closest_line}

## Top 5 dichtstbijzijnde zaken

{table}

## Concurrentiebeoordeling

{data['assessment_text']}
{chr(10) + chr(10) + "## AI-gegenereerde interpretatie (AI-assisted)" + chr(10) + chr(10) + data['ai_narrative'] if data.get('ai_narrative') else ""}

## Beperkingen

OpenStreetMap-data kan onvolledig of verouderd zijn. Beschouw dit rapport als een indicatie,
niet als een volledig marktonderzoek. Valideer de resultaten altijd via lokaal veldonderzoek
voordat je een zakelijke beslissing neemt.
"""
    return qmd_content


@app.route("/", methods=["GET", "POST"])
def home():
    location = None
    error = None
    establishments = None
    total_count = 0
    closest_distance = None
    selected_category = "cafe"
    assessment_text = None
    address_value = ""
    ai_narrative = None

    if request.method == "POST":
        address = request.form.get("address", "").strip()
        category = request.form.get("category", "cafe")
        selected_category = category
        address_value = address

        if not address:
            error = "Vul een adres in."
        else:
            result = run_search(address, category)
            if result is None:
                error = "Adres niet gevonden. Probeer een specifieker adres."
            else:
                location = result["location"]
                establishments = result["establishments"]
                total_count = result["total_count"]
                closest_distance = result["closest_distance"]
                assessment_text = result["assessment_text"]
                ai_narrative = result["ai_narrative"]

    return render_template(
        "index.html",
        ai_narrative=ai_narrative,
        location=location,
        error=error,
        establishments=establishments,
        total_count=total_count,
        closest_distance=closest_distance,
        selected_category=selected_category,
        assessment_text=assessment_text,
        radius=RADIUS_METERS,
        address_value=address_value
    )


@app.route("/report", methods=["POST"])
def report():
    address = request.form.get("address", "").strip()
    category = request.form.get("category", "cafe")

    if not address:
        return "Vul een adres in voordat je een rapport genereert.", 400

    result = run_search(address, category)
    if result is None:
        return "Adres niet gevonden. Probeer een specifieker adres.", 400

    os.makedirs(REPORTS_DIR, exist_ok=True)
    qmd_path = os.path.join(REPORTS_DIR, "rapport.qmd")
    pdf_path = os.path.join(REPORTS_DIR, "rapport.pdf")

    qmd_content = build_qmd(result, address)
    with open(qmd_path, "w", encoding="utf-8") as f:
        f.write(qmd_content)

    try:
        subprocess.run(
            ["quarto", "render", qmd_path, "--to", "pdf"],
            check=True,
            capture_output=True,
            text=True
        )
    except subprocess.CalledProcessError as e:
        return f"Fout bij het genereren van het rapport:<br><pre>{e.stderr}</pre>", 500

    return send_file(pdf_path, as_attachment=True, download_name="horeca_rapport.pdf")


if __name__ == "__main__":
    app.run(debug=True, port=5050)