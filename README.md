# Urban Air Quality Assistant

A clean, responsive, accessible web application built for **PromptWars Challenge 6** to help families and communities handle severe winter smog and urban air pollution.

## Key Features

- **Tailored Guidance Inputs**
  - **Quick Winter Smog Scenarios**: One-click `Severe Winter Smog — Family (AQI 250–400+)` and `Severe Winter Smog — Commuter (AQI 250–400+)` presets to test severe inversion alerts immediately.
  - **City or Neighborhood**: Quick city presets (`Lahore`, `Delhi`, `Beijing`, `Los Angeles`, `London`, `Mexico City`) plus custom city/neighborhood input (e.g., `Gulberg, Lahore`).
  - **Household / Lifestyle Profile**: `Family (Children / Elderly)`, `Daily Commuter`, `Work-from-Home`, and `Outdoor Exercise / Active`, plus a toggle to prioritize protections for sensitive groups (children, older adults, asthma).
  - **Air Quality / Smog Severity**: `Good` (AQI 0–50), `Moderate` (AQI 51–100), `Poor / Smog` (AQI 101–200), and `Severe` (AQI 250–400+).
- **Three Structured Action Categories**
  - **Low-Emission Daily Routines**: Ventilation timing windows, mid-day outdoor scheduling, commute routing, and low-smoke cooking adjustments.
  - **Indoor Air Quality Hacks**: Draft sealing, designated clean-air room setup, DIY box-fan MERV-13 filtration, damp mopping, and kitchen exhaust habits.
  - **Sustainable Alternatives**: Zero-burning yard waste habits, trip-chaining, idle-free pickup zones, electric appliance shifts, and community alert sharing.
- **Clear "Why This Helps" Impact Explanations**: Every recommendation explains how it reduces PM2.5/NO₂ exposure or lowers local/indoor emissions.
- **Interactive Action Tracker**: Check off completed daily steps (persisted in `localStorage`), filter by category, copy the tailored plan to clipboard, or print a clean household sheet.
- **Offline / Demo Mode + Optional Gemini Integration**:
  - Works out of the box with zero external dependencies and no API key required using a curated local knowledge base (`public/data/recommendations.json`).
  - Optionally connects to the Google Gemini REST API (`GEMINI_API_KEY` via `.env` or environment variables) with automatic fallback to the built-in engine if the key is absent or the network is unavailable.
- **Accessible & Lightweight**: Semantic HTML5 landmarks, skip link, ARIA live regions, `:focus-visible` keyboard outlines, high-contrast colors, responsive layout, and zero `node_modules` or build artifacts.

## Project Structure

```text
urban-air-quality-assistant/
├── .env.example                    # Template for optional Gemini API & port config
├── .gitignore                      # Excludes node_modules, build/dist, .env, caches
├── air_quality_engine.py           # Validation, offline engine, and optional Gemini client
├── server.py                       # Zero-dependency Python HTTP server & API endpoints
├── public/
│   ├── index.html                  # Accessible semantic UI
│   ├── styles.css                  # Responsive, high-contrast, print-friendly styles
│   ├── app.js                      # Frontend controller, checklist, copy/print actions
│   ├── engine.js                   # Browser-side fallback engine for static hosting
│   └── data/
│       └── recommendations.json    # Single-source-of-truth presets & guidance dataset
└── tests/
    └── test_app.py                 # Unit, API, Gemini-mock, and accessibility markup tests
```

## How to Run Locally

**Prerequisites:** Python 3.10+ (uses Python standard library only; no `pip install` or `npm install` needed).

1. Start the local server:
   ```bash
   python server.py
   ```
   *(On Windows if `python` points to Anaconda or another path, run `C:\Users\Admin\anaconda3\python.exe server.py` or your Python 3 executable.)*
2. Open your browser to [http://127.0.0.1:8000](http://127.0.0.1:8000).

### Optional: Enable Google Gemini API Mode

The app runs cleanly in **Built-in Demo Mode** without any API key. To enable live Gemini-tailored generation:

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Set `GEMINI_API_KEY` in `.env` (never commit `.env`—it is ignored by `.gitignore`):
   ```env
   GEMINI_API_KEY=your_api_key_here
   GEMINI_MODEL=gemini-2.5-flash
   ```
3. Restart `python server.py`. The header status badge will show `Gemini AI Connected`. If the API is unreachable or returns invalid output, the server automatically falls back to the built-in offline engine.

## How to Run Tests

Run the local automated test suite with Python's built-in `unittest` runner:

```bash
python -m unittest discover -s tests -v
```

The suite verifies:
- Dataset coverage across all profile × severity combinations and presence of `whyThisHelps` explanations
- Preset city/neighborhood matching and custom location handling
- `.env` parsing and secret non-disclosure in `/api/health`
- Mocked Gemini API request/response handling and graceful offline fallback
- Live HTTP server endpoints (`/`, `/styles.css`, `/app.js`, `/engine.js`, `/api/recommendations`), input validation (`400`), path-traversal protection, and semantic HTML accessibility landmarks

## Where GenAI / Antigravity Was Used

- **Application Design & Implementation with Antigravity**: Antigravity assisted in structuring the zero-dependency Python backend, responsive accessible frontend (`index.html`, `styles.css`, `app.js`), the curated winter-smog knowledge base (`public/data/recommendations.json`), and the automated `unittest` suite (`tests/test_app.py`).
- **Runtime Optional GenAI Integration**: `air_quality_engine.py` includes optional Google Gemini (`generateContent`) integration via environment variables (`GEMINI_API_KEY`) to dynamically tailor household action plans while enforcing a strict JSON schema and falling back seamlessly to deterministic offline guidance.
