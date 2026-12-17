# ✈️ AI Travel Planner

**Wander further. Spend smarter.**

An AI-powered travel planner that turns a destination, trip length, budget and interests into a personalized day-by-day itinerary, an honest budget analysis, an interactive map and a downloadable PDF. If the trip is over budget, the Smart Budget Optimizer creates a cheaper version and shows exactly how much you save.

Built for **Claude Code Build Day, Everyday track**.

---

## Features

- **Personalized itineraries.** Google Gemini plans every day with morning, afternoon and evening activities that match your interests.
- **Attraction photos.** Free-licensed images from Wikipedia/Wikimedia Commons, with source and license links.
- **Budget analysis.** Four expense categories, total expenses, remaining budget (or *Over Budget By*), utilization progress bar, donut and comparison charts. All financial values are calculated in Python, not by the AI.
- **Smart Budget Optimizer.** For over-budget trips, one click generates a cheaper plan (budget stays, public transport, local food, free attractions) while keeping the destination, duration and interests. It shows a side-by-side comparison, total savings, savings %, utilization and status. Estimates stay realistic and are never forced to fit an impossible budget.
- **Interactive travel map.**
  - Every attraction is geocoded with OpenStreetMap Nominatim, using real coordinates and never AI-invented ones.
  - Numbered, color-coded markers per day, connected in visiting order.
  - Entire-trip or single-day view, with the map automatically fitted to the stops.
  - Popups with day, stop, activity details and an **Open in Google Maps** button.
  - Per-leg and daily **straight-line** distances, clearly labeled as such. Connector lines show visiting order, not road routes.
  - Switch between the original and optimized plans.
- **PDF export.** A branded sea-green PDF with trip details, full itinerary, budget breakdown, utilization, disclaimer and page numbers, for both the original and the optimized plan.
- **Premium UI.** "Boarding pass" design with a hero banner, floating search card, day cards and a custom theme.

## Technology Stack

| Area | Technology |
|---|---|
| UI | Streamlit, custom CSS |
| AI | Google Gemini (`google-genai`) |
| Charts | Plotly |
| PDF | ReportLab |
| Map | Folium, streamlit-folium, OpenStreetMap tiles |
| Geocoding | OpenStreetMap Nominatim (free, no API key) |
| Images | Wikipedia API (Wikimedia Commons) |
| Config | python-dotenv |

## Architecture

```
app.py            Streamlit UI: form, session state, itinerary, budget, map, optimizer, downloads
llm_service.py    Gemini prompts (plan + optimization), strict JSON validation, Wikipedia images
budget.py         Pure-Python budget math: totals, utilization, status, savings
map_service.py    Nominatim geocoding (disk cache, 1 req/s rate limit, retries), distances, Folium map
pdf_generator.py  ReportLab PDF builder with page numbers
style.css         Custom design system
.streamlit/       Light theme configuration
assets/           Hero banner image
```

**Data flow:** form input → Gemini returns a JSON plan → it is validated → `budget.py` computes the financials → everything is stored in `st.session_state`. Reruns, downloads and map interactions reuse the stored data with **no extra API calls**. Geocoding results are cached per plan in the session and on disk in `.cache/`.

## Setup

**Requirements:** Python 3.12+ and a free Gemini API key.

```bash
git clone <your-repo-url>
cd AI-Travel-Planner

python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt

# Add your API key
cp .env.example .env        # Windows: copy .env.example .env
# then edit .env and set GEMINI_API_KEY

streamlit run app.py
```

Open http://localhost:8501.

## Limitations

- All prices are **AI-generated estimates**, not real-time prices. Intercity travel is excluded.
- Map distances are **straight-line (as-the-crow-flies)** estimates. Actual road distances are longer, and no routing service is used.
- Nominatim allows 1 request per second, so the first map for a new trip takes a few seconds (cached afterwards). Some AI-suggested places may not be found and are listed below the map.
- Plans assume a solo traveler. Trip length is 1–15 days.
- PDF amounts show "INR" instead of "₹" because the standard PDF fonts lack the rupee symbol.
- Gemini API failures (quota/network) show a generic error message.
- Requires internet access for Gemini, images, map tiles, geocoding and web fonts.

## Built with Claude Code

The original app (Gemini itinerary, budget analysis, charts, images) was extended and polished with **Claude Code** during Build Day:

1. **Codebase review.** Analyzed the architecture and identified gaps (lost state on rerun, unused disclaimer, serial image loading, empty README, unpinned dependencies).
2. **PDF export.** Created `pdf_generator.py` with ReportLab and moved the plan into session state so downloads don't reset the itinerary.
3. **Smart Budget Optimizer.** Added the Gemini optimization prompt, a shared validated request helper, Python savings math and a side-by-side comparison with an optimized PDF.
4. **UI redesign.** Built a "boarding pass" visual identity: hero, floating search card, day cards, styled charts, savings banner and export card.
5. **Interactive map.** Created `map_service.py` with Nominatim geocoding, disk caching, rate limiting, retries, graceful failures, day colors, straight-line distances and Google Maps links.
6. **Quality pass.** Fixed the negative remaining-budget display, pinned dependency versions, ran automated regression tests (Streamlit AppTest with mocked APIs) and checked the rendered UI with screenshots.

---

*All prices are AI-generated estimates. Map data © OpenStreetMap contributors.*
