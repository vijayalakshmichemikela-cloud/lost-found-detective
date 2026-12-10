# Lost & Found Detective

An AI-powered campus Lost & Found web application that matches lost and found items, explains its reasoning like a detective, and verifies true ownership before releasing a claim.

## The Problem It Solves

Campus lost-and-found desks often rely on messy spreadsheets or generic bulletin boards where items sit unclaimed because descriptions don't match word-for-word, photos go unanalyzed, and staff have no easy way to verify whether a claimer is the real owner. Lost & Found Detective solves this by turning every report into a structured case file with transparent AI evidence and secret-detail ownership verification.

## Features

- **Report Lost & Found Items**: Shared reporting workflow for both lost and found items (name, category, color, brand, campus location, date, detailed description, and optional photo; found items also record where the item is currently kept and an optional hidden detail).
- **Vision AI Photo Analysis**: Uploaded photos are sent to the Gemini Vision LLM to extract item type, primary color, visible brand/logos, and distinctive marks, saved right alongside the report.
- **Detective Matching Engine**: Compares a lost item against all open found items and returns the top 3 matches with a `0–100` score, **Evidence For**, **Evidence Against**, and a one-line detective reasoning summary.
- **Confidence Tiers**:
  - `75–100`: **Strong Lead**
  - `40–74`: **Possible Lead**
  - `0–39`: **Cold Case**
- **Detective Follow-Up Loop**: For **Possible Lead** matches, the AI asks 1–2 targeted follow-up questions so the user can add extra clues and re-run matching.
- **Ownership Verification (Anti-False-Claim Lock)**: When claiming a found item that has a hidden detail, the AI generates a verification question without revealing the secret, evaluates the claimer's answer, and allows one retry if needed. Items without a hidden detail can be claimed directly.
- **Campus Dashboard & Case-File UI**: Dark navy and amber detective theme listing all Lost and Found items with `Open`, `Matched`, and `Claimed` statuses, pre-loaded with 6 found items and 3 lost items for instant testing.
- **Automatic Fallback Reliability**: If the AI API key is missing, fails, or times out, the app automatically switches to deterministic keyword/attribute matching and displays `"Basic matching used (AI unavailable)"`.
- **Browser Voice Assistant**: Uses the browser's built-in Web Speech API (`SpeechRecognition` and `speechSynthesis`) for voice dictation on descriptions, follow-up answers, and ownership verification, plus a **Read aloud** button on case cards and questions (automatically hidden if unsupported).

## How the AI Matching Works

1. **Public Profile Assembly**: Each lost item (plus any follow-up clues) and every open found item is formatted with its name, category, color, brand, campus location, date, description, and Vision AI photo notes. Confidential `hidden_detail` fields are **excluded** from matching prompts so secrets are never leaked.
2. **Prompt & Scoring Logic**: The Gemini LLM acts as a campus detective, evaluating category alignment, brand/model consistency, color compatibility, location proximity, and distinctive traits. Contradictions (such as conflicting brands, sizes, or colors) are penalized so near-misses stay below `75`.
3. **Structured Output & Fallback**: The AI returns JSON with the top 3 `found_id` matches, `0–100` scores, `evidence_for` / `evidence_against` lists, one-line `reasoning`, and `followup_questions` for `40–74` scores. When offline or unconfigured, `fallback_keyword_match()` computes weighted scores across category, color, brand, numeric specs/sizes, descriptive tokens, and campus location.

## How Ownership Verification Works

1. When logging a found item, the finder can enter a **Hidden Detail** (e.g., *"silver lightning bolt pin inside the front zipper pocket"*). This field is never displayed on the dashboard or results page.
2. When someone clicks **Claim this item**, the AI converts the hidden detail into an open-ended question without hinting at the answer (e.g., *"Is there anything inside the front zipper pocket? Please describe it."*).
3. The AI compares the claimer's response semantically against the hidden detail:
   - **Verified**: Both the found item and matching lost report are marked **Claimed**, and the pickup location (`kept_at`) is revealed.
   - **Not Verified**: A polite explanation is shown and **one retry** is allowed before referring the user to the campus desk in person with ID.

## Setup & Running the App

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
2. **Add the API Key Secret**:
   - In **Replit Secrets** (or your environment / `.env` file), add:
     - Key: `GEMINI_API_KEY`
     - Value: your Google Gemini API key (get one from Google AI Studio).
   - *(Optional)* If `GEMINI_API_KEY` is omitted, the app still runs cleanly using the built-in keyword fallback matcher.
3. **Run the Flask server**:
   ```bash
   python app.py
   ```
4. **Open the app in a new tab**:
   - Locally: open `http://127.0.0.1:5000` (or `http://localhost:5000`) in a new browser tab.
   - On Replit: click **Open in a new tab** in the Webview preview toolbar once the server starts on port `5000`.

## Running the Tests

Run the 8-case matching evaluation script (5 true matches + 3 near-misses):

```bash
python tests.py
```

This prints each case result, outputs `Correct top match in X of 8 cases`, and saves the full report to `results.txt`.

## Tech Stack

- **Backend**: Python, Flask, SQLite (`sqlite3`)
- **AI / Vision**: Google Gemini API (`gemini-2.5-flash` via `httpx`) + deterministic Python fallback matcher
- **Frontend**: Jinja2 HTML templates, inline CSS, vanilla JavaScript, Browser Web Speech API

## Future Scope

- Campus SSO / student login and user accounts
- Real-time chat between finders and owners
- Email / push notifications when a Strong Lead appears
- Native iOS and Android mobile app
