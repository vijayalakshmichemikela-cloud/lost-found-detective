"""
Lost & Found Detective - Campus AI Lost & Found Web Application
Backend: Flask + SQLite + Gemini Vision/LLM + Deterministic Fallback Matching
"""

import base64
import json
import mimetypes
import os
import re
import sqlite3
import uuid
from datetime import datetime

import httpx
from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.utils import secure_filename

# Load environment variables from .env if present (Replit Secrets are injected automatically)
load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "lost_found.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

# Gemini Vision-capable API configuration (set GEMINI_API_KEY in Replit Secrets)
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_API_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
)

CATEGORIES = [
    "Backpack",
    "Electronics",
    "Wallet",
    "Water Bottle",
    "Keys",
    "Umbrella",
    "Accessories",
    "Books & Stationery",
    "Clothing",
    "Other",
]

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of",
    "with", "by", "from", "is", "are", "was", "were", "it", "its", "my", "this",
    "that", "has", "have", "had", "near", "around", "inside", "outside", "small",
    "medium", "large", "item", "found", "lost", "campus", "unknown", "other",
}

KNOWN_COLORS = {
    "black", "white", "blue", "navy", "teal", "red", "green", "brown", "tan",
    "gray", "grey", "silver", "gold", "pink", "purple", "orange", "yellow",
    "maroon", "beige", "clear", "transparent",
}

KNOWN_BRANDS = {
    "north face", "the north face", "jansport", "herschel", "fjallraven", "nike",
    "adidas", "apple", "iphone", "samsung", "galaxy", "google", "pixel", "sony",
    "dell", "hp", "lenovo", "fossil", "coach", "ridge", "hydro flask", "hydroflask",
    "yeti", "stanley", "nalgene", "owala", "totes", "schlage", "master lock",
    "kryptonite", "anker", "logitech",
}

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "lost-found-detective-campus-key")
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB upload limit


class AIUnavailableError(Exception):
    """Raised when the vision/LLM API key is missing, times out, or fails."""


# ---------------------------------------------------------------------------
# Database Setup & Sample Data
# ---------------------------------------------------------------------------

def get_db_connection(db_path=None):
    """Open a SQLite connection with dictionary-style row access."""
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path=None):
    """Create the items table and uploads folder if they do not exist."""
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    conn = get_db_connection(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_type TEXT NOT NULL CHECK(item_type IN ('lost', 'found')),
                item_name TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT DEFAULT '',
                color TEXT DEFAULT '',
                brand TEXT DEFAULT '',
                location TEXT DEFAULT '',
                date_reported TEXT DEFAULT '',
                kept_at TEXT DEFAULT '',
                hidden_detail TEXT DEFAULT '',
                photo_filename TEXT DEFAULT '',
                photo_analysis TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Open' CHECK(status IN ('Open', 'Matched', 'Claimed')),
                claimed_by_lost_id INTEGER DEFAULT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def seed_sample_data(db_path=None):
    """Pre-load 6 found items and 3 lost items on first run so the demo works immediately."""
    conn = get_db_connection(db_path)
    try:
        count = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        if count > 0:
            return

        sample_items = [
            # --- 6 Pre-loaded Found Items (backpack, phone, wallet, water bottle, keys, umbrella) ---
            (
                "found",
                "Black North Face Borealis Backpack",
                "Backpack",
                "28L black nylon backpack with padded laptop sleeve, scuffed bottom corner, and paracord zipper pulls.",
                "Black",
                "The North Face",
                "Science Hall Room 204",
                "2026-12-08",
                "Campus Security Desk - Main Building",
                "Silver lightning bolt enamel pin and a faded robotics club sticker inside the small front zipper pocket",
                "",
                "Black North Face nylon daypack with two main compartments, mesh side pockets, and braided zipper pulls.",
                "Open",
            ),
            (
                "found",
                "iPhone 15 in Clear MagSafe Case",
                "Electronics",
                "Blue-tinted smartphone inside a slightly yellowed clear MagSafe case with a tiny hairline scratch near the top speaker.",
                "Blue",
                "Apple",
                "Student Union Food Court",
                "2026-12-09",
                "Student Union Info Desk",
                "Small yellow sticky note with handwritten code '42-18' tucked behind the clear phone case",
                "",
                "Apple smartphone with dual diagonal cameras inside a transparent magnetic ring case.",
                "Open",
            ),
            (
                "found",
                "Brown Leather Bifold Wallet",
                "Wallet",
                "Worn chestnut brown leather bifold wallet with contrast stitching and several campus cafe receipts inside.",
                "Brown",
                "Fossil",
                "Main Library 3rd Floor Quiet Zone",
                "2026-12-08",
                "Main Library Circulation Desk",
                "Folded photobooth strip of two friends and a metro transit card behind the clear ID window",
                "",
                "Classic brown leather bifold wallet showing light everyday creasing along the spine.",
                "Open",
            ),
            (
                "found",
                "Teal Hydro Flask 32oz Water Bottle",
                "Water Bottle",
                "32oz wide-mouth insulated stainless water bottle in teal with black straw lid, small dent on the side, and a mountain sticker.",
                "Teal",
                "Hydro Flask",
                "Recreation Center Gym Court 2",
                "2026-12-09",
                "Rec Center Front Desk",
                "Initials 'M.K.' written in silver marker underneath the silicone boot on the base",
                "",
                "Teal insulated stainless bottle with black flip-straw cap and outdoor mountain decal.",
                "Open",
            ),
            (
                "found",
                "Silver Keyring with Dorm & Bike Keys",
                "Keys",
                "Split keyring holding two brass dorm keys, one U-lock bicycle key, and a black campus RFID access fob.",
                "Silver",
                "Schlage",
                "Bike Rack outside Engineering Building",
                "2026-12-07",
                "Engineering Dept Office Room 101",
                "Tiny brass compass charm attached beside a green plastic tag marked '314B'",
                "",
                "Metal key ring with three metal keys and a small black rectangular RFID key fob.",
                "Open",
            ),
            (
                "found",
                "Navy Compact Folding Umbrella",
                "Umbrella",
                "Compact automatic folding umbrella in dark navy blue with a matte black rubberized handle and Velcro wrist strap.",
                "Navy",
                "Totes",
                "Campus Shuttle Stop B",
                "2026-12-09",
                "Campus Security Desk - Main Building",
                "",  # Intentionally blank to demonstrate direct claiming without hidden detail
                "",
                "Dark navy compact collapsible umbrella with wrist loop and black handle.",
                "Open",
            ),
            # --- 3 Pre-loaded Lost Items ---
            (
                "lost",
                "Black North Face Backpack",
                "Backpack",
                "Left my black North Face backpack after physics lecture. Has a padded laptop sleeve and braided paracord zipper pulls.",
                "Black",
                "The North Face",
                "Science Hall Lecture Room 204",
                "2026-12-08",
                "",
                "",
                "",
                "",
                "Open",
            ),
            (
                "lost",
                "Teal Metal Water Bottle",
                "Water Bottle",
                "Lost my teal metal water bottle after evening practice. Not sure of the brand.",
                "Teal",
                "",
                "Campus Athletic Complex",
                "2026-12-09",
                "",
                "",
                "",
                "",
                "Open",
            ),
            (
                "lost",
                "Brown Fossil Leather Wallet",
                "Wallet",
                "Dropped my brown leather Fossil bifold wallet somewhere near the 3rd floor study tables in the library.",
                "Brown",
                "Fossil",
                "Main Library 3rd Floor",
                "2026-12-08",
                "",
                "",
                "",
                "",
                "Open",
            ),
        ]

        conn.executemany(
            """
            INSERT INTO items (
                item_type, item_name, category, description, color, brand,
                location, date_reported, kept_at, hidden_detail,
                photo_filename, photo_analysis, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            sample_items,
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Gemini Vision & LLM Helper
# ---------------------------------------------------------------------------

def get_gemini_api_key():
    """Return the configured Gemini API key from environment variables."""
    return os.environ.get("GEMINI_API_KEY", "").strip()


def _extract_json_from_text(raw_text):
    """Strip markdown fences if present and parse JSON safely."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def call_gemini_api(parts, expect_json=False, timeout=18.0):
    """Call Gemini generateContent endpoint with text and optional inline image parts."""
    api_key = get_gemini_api_key()
    if not api_key:
        raise AIUnavailableError("GEMINI_API_KEY is not configured.")

    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"temperature": 0.2},
    }
    if expect_json:
        payload["generationConfig"]["responseMimeType"] = "application/json"

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                GEMINI_API_URL,
                params={"key": api_key},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise AIUnavailableError(f"Vision/LLM API request failed: {exc}") from exc

    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AIUnavailableError("Unexpected response format from AI API.") from exc

    if expect_json:
        try:
            return _extract_json_from_text(text)
        except ValueError as exc:
            raise AIUnavailableError(f"AI returned invalid JSON: {exc}") from exc
    return text.strip()


# ---------------------------------------------------------------------------
# Photo Upload & Vision Analysis
# ---------------------------------------------------------------------------

def allowed_file(filename):
    """Check whether an uploaded filename has an allowed image extension."""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_uploaded_photo(file_storage):
    """Save an uploaded photo safely to the uploads folder and return its filename."""
    if not file_storage or not file_storage.filename:
        return ""
    if not allowed_file(file_storage.filename):
        raise ValueError("Unsupported image format. Please upload PNG, JPG, GIF, or WEBP.")

    safe_name = secure_filename(file_storage.filename)
    unique_name = f"{uuid.uuid4().hex[:10]}_{safe_name}"
    dest_path = os.path.join(UPLOAD_FOLDER, unique_name)
    file_storage.save(dest_path)
    return unique_name


def analyze_item_photo(image_path):
    """Use the vision LLM to describe item type, color, brand, and distinctive marks."""
    if not image_path or not os.path.exists(image_path):
        return "", False

    mime_type, _ = mimetypes.guess_type(image_path)
    if not mime_type or not mime_type.startswith("image/"):
        mime_type = "image/jpeg"

    try:
        with open(image_path, "rb") as img_file:
            encoded_image = base64.b64encode(img_file.read()).decode("utf-8")

        parts = [
            {
                "text": (
                    "You are a campus Lost & Found Detective examining an evidence photo. "
                    "Write a concise 1-2 sentence objective description covering: "
                    "(1) item type, (2) primary colors, (3) visible brand or logo if readable, "
                    "and (4) distinctive marks, stickers, scratches, or accessories."
                )
            },
            {
                "inline_data": {
                    "mime_type": mime_type,
                    "data": encoded_image,
                }
            },
        ]
        summary = call_gemini_api(parts, expect_json=False, timeout=20.0)
        return summary, True
    except (AIUnavailableError, OSError):
        return "", False


# ---------------------------------------------------------------------------
# Confidence Tier & Token Normalization Helpers
# ---------------------------------------------------------------------------

def get_confidence_tier(score):
    """Map numeric score (0-100) to detective tier label and CSS badge key."""
    if score >= 75:
        return "Strong Lead", "strong"
    if score >= 40:
        return "Possible Lead", "possible"
    return "Cold Case", "cold"


def _normalize_tokens(text):
    """Lowercase alphanumeric tokens excluding common stopwords."""
    if not text:
        return set()
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if w not in STOPWORDS and len(w) > 1}


def _extract_explicit_brands(item):
    """Find known brand names mentioned in the brand field, item name, or description."""
    combined = " ".join(
        [item.get("brand", ""), item.get("item_name", ""), item.get("description", "")]
    ).lower()
    found = set()
    for brand in KNOWN_BRANDS:
        if re.search(rf"\b{re.escape(brand)}\b", combined):
            # Canonicalize common aliases
            if brand in ("the north face", "north face"):
                found.add("north face")
            elif brand in ("hydroflask", "hydro flask"):
                found.add("hydro flask")
            elif brand in ("iphone", "apple"):
                found.add("apple")
            elif brand in ("galaxy", "samsung"):
                found.add("samsung")
            elif brand in ("pixel", "google"):
                found.add("google")
            else:
                found.add(brand)
    return found


def _extract_explicit_colors(item):
    """Find color words in the color field, item name, and description."""
    combined = " ".join(
        [item.get("color", ""), item.get("item_name", ""), item.get("description", "")]
    ).lower()
    words = set(re.findall(r"[a-z]+", combined))
    colors = words & KNOWN_COLORS
    # Treat gray/grey as equivalent and navy/blue as compatible
    normalized = set()
    for c in colors:
        if c == "grey":
            normalized.add("gray")
        else:
            normalized.add(c)
    return normalized


def _colors_compatible(colors_a, colors_b):
    """Return True if color sets overlap or are close shades (e.g., navy and blue)."""
    if not colors_a or not colors_b:
        return None  # Insufficient info
    if colors_a & colors_b:
        return True
    close_pairs = [{"blue", "navy"}, {"blue", "teal"}, {"brown", "tan"}, {"gray", "silver"}]
    for pair in close_pairs:
        if (colors_a & pair) and (colors_b & pair):
            return True
    return False


# ---------------------------------------------------------------------------
# Matching Engine (AI + Deterministic Keyword Fallback)
# ---------------------------------------------------------------------------

def _public_item_profile(item):
    """Build a public dict of an item for matching, excluding hidden_detail."""
    return {
        "id": item["id"],
        "item_name": item.get("item_name", ""),
        "category": item.get("category", ""),
        "color": item.get("color", ""),
        "brand": item.get("brand", ""),
        "location": item.get("location", ""),
        "date_reported": item.get("date_reported", ""),
        "description": item.get("description", ""),
        "photo_analysis": item.get("photo_analysis", ""),
    }


def ai_match_items(lost_item, found_items, extra_clues=""):
    """Ask the LLM detective to compare the lost item against all open found items."""
    lost_profile = _public_item_profile(lost_item)
    if extra_clues:
        lost_profile["owner_followup_clues"] = extra_clues

    candidates = [_public_item_profile(f) for f in found_items]

    prompt = (
        "You are an expert Campus Lost & Found Detective. Compare the LOST item against "
        "each candidate FOUND item and identify the top 3 best matches.\n\n"
        "Scoring rules (0 to 100):\n"
        "- 75-100 (Strong Lead): Category, item type, color, brand, and key details strongly align.\n"
        "- 40-74 (Possible Lead): Category/type align, or some traits match, but brand, model, or key details are missing/ambiguous.\n"
        "- 0-39 (Cold Case): Different category, conflicting brand/model/size, or conflicting colors.\n"
        "- Strictly penalize contradictions (e.g., North Face vs JanSport, iPhone 15 vs iPhone 13, 32oz vs 20oz, Black vs Red).\n"
        "- For Possible Lead (score 40-74), provide 1-2 short, helpful followup_questions to narrow it down.\n"
        "- For Strong Lead or Cold Case, set followup_questions to an empty list [].\n\n"
        f"LOST ITEM:\n{json.dumps(lost_profile, indent=2)}\n\n"
        f"CANDIDATE FOUND ITEMS:\n{json.dumps(candidates, indent=2)}\n\n"
        "Return valid JSON in this exact structure:\n"
        "{\n"
        '  "matches": [\n'
        "    {\n"
        '      "found_id": 1,\n'
        '      "score": 88,\n'
        '      "evidence_for": ["Same category (Backpack)", "Both are black North Face bags"],\n'
        '      "evidence_against": ["Exact pocket contents unverified"],\n'
        '      "reasoning": "Strong match on brand, color, location, and zipper pull details.",\n'
        '      "followup_questions": []\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "Return at most 3 matches sorted from highest score to lowest."
    )

    result = call_gemini_api([{"text": prompt}], expect_json=True, timeout=22.0)
    raw_matches = result.get("matches", []) if isinstance(result, dict) else []
    if not isinstance(raw_matches, list) or not raw_matches:
        raise AIUnavailableError("AI returned an empty matches list.")

    found_by_id = {f["id"]: f for f in found_items}
    parsed_matches = []
    seen_ids = set()

    for entry in raw_matches:
        try:
            fid = int(entry.get("found_id"))
        except (TypeError, ValueError):
            continue
        if fid not in found_by_id or fid in seen_ids:
            continue
        seen_ids.add(fid)

        score = max(0, min(100, int(round(float(entry.get("score", 0))))))
        tier_label, tier_class = get_confidence_tier(score)
        followups = entry.get("followup_questions") or []
        if tier_class != "possible":
            followups = []

        parsed_matches.append(
            {
                "found_item": found_by_id[fid],
                "score": score,
                "tier_label": tier_label,
                "tier_class": tier_class,
                "evidence_for": [str(x) for x in (entry.get("evidence_for") or [])][:4],
                "evidence_against": [str(x) for x in (entry.get("evidence_against") or [])][:4],
                "reasoning": str(entry.get("reasoning", "Evaluated by AI detective.")),
                "followup_questions": [str(q) for q in followups][:2],
            }
        )

    if not parsed_matches:
        raise AIUnavailableError("No valid found_ids in AI matching response.")

    parsed_matches.sort(key=lambda m: m["score"], reverse=True)
    return parsed_matches[:3]


def fallback_keyword_match(lost_item, found_items, extra_clues=""):
    """
    Deterministic keyword & attribute matching used when the AI API is unavailable.
    Scores category, color, brand, model/size conflicts, descriptive keywords, and location.
    """
    lost_text = " ".join(
        [
            lost_item.get("item_name", ""),
            lost_item.get("description", ""),
            lost_item.get("photo_analysis", ""),
            extra_clues or "",
        ]
    )
    lost_for_extraction = dict(lost_item)
    if extra_clues:
        lost_for_extraction["description"] = f"{lost_item.get('description', '')} {extra_clues}"

    lost_tokens = _normalize_tokens(lost_text)
    lost_brands = _extract_explicit_brands(lost_for_extraction)
    lost_colors = _extract_explicit_colors(lost_for_extraction)
    lost_cat = (lost_item.get("category") or "").strip().lower()
    lost_loc_tokens = _normalize_tokens(lost_item.get("location", ""))
    lost_nums = set(re.findall(r"\b\d+(?:oz|gb|tb|l)?\b", lost_text.lower()))

    scored_matches = []

    for found in found_items:
        score = 0
        evidence_for = []
        evidence_against = []

        found_cat = (found.get("category") or "").strip().lower()
        found_text = " ".join(
            [
                found.get("item_name", ""),
                found.get("description", ""),
                found.get("photo_analysis", ""),
            ]
        )
        found_tokens = _normalize_tokens(found_text)
        found_brands = _extract_explicit_brands(found)
        found_colors = _extract_explicit_colors(found)
        found_loc_tokens = _normalize_tokens(found.get("location", ""))
        found_nums = set(re.findall(r"\b\d+(?:oz|gb|tb|l)?\b", found_text.lower()))

        # 1. Category check (major signal)
        if lost_cat and found_cat:
            if lost_cat == found_cat:
                score += 28
                evidence_for.append(f"Matching category: {found['category']}")
            else:
                score -= 30
                evidence_against.append(
                    f"Category mismatch: lost {lost_item['category']} vs found {found['category']}"
                )

        # 2. Color comparison
        color_cmp = _colors_compatible(lost_colors, found_colors)
        if color_cmp is True:
            shared_c = sorted(lost_colors & found_colors) or sorted(found_colors)
            score += 18
            evidence_for.append(f"Color aligns ({', '.join(shared_c)})")
        elif color_cmp is False:
            score -= 22
            evidence_against.append(
                f"Color conflict: lost '{lost_item.get('color') or ', '.join(lost_colors)}' "
                f"vs found '{found.get('color') or ', '.join(found_colors)}'"
            )
        else:
            evidence_against.append("Color not fully specified on one report")

        # 3. Brand comparison (awards match, penalizes conflicting brands)
        if lost_brands and found_brands:
            if lost_brands & found_brands:
                score += 22
                evidence_for.append(f"Brand matches ({', '.join(sorted(lost_brands & found_brands)).title()})")
            else:
                score -= 28
                evidence_against.append(
                    f"Brand mismatch: {', '.join(sorted(lost_brands)).title()} vs "
                    f"{', '.join(sorted(found_brands)).title()}"
                )
        elif found_brands and not lost_brands:
            evidence_against.append("Lost report does not specify the brand")
        elif lost_brands and not found_brands:
            evidence_against.append("Found report does not confirm the brand")

        # 4. Specific model/size numbers (e.g., iPhone 15 vs 13, 32oz vs 20oz)
        if lost_nums and found_nums:
            if lost_nums & found_nums:
                score += 10
                evidence_for.append(f"Matching spec/size ({', '.join(sorted(lost_nums & found_nums))})")
            else:
                score -= 22
                evidence_against.append(
                    f"Model/size difference: {', '.join(sorted(lost_nums))} vs {', '.join(sorted(found_nums))}"
                )

        # 5. Keyword overlap across item name, description, and photo analysis
        overlap = lost_tokens & found_tokens
        # Exclude pure brand/color words already counted so distinctive marks shine
        non_trivial = overlap - KNOWN_COLORS
        if non_trivial:
            keyword_pts = min(26, len(non_trivial) * 5)
            score += keyword_pts
            sample_words = ", ".join(sorted(non_trivial)[:5])
            evidence_for.append(f"Shared descriptive clues: {sample_words}")
        else:
            evidence_against.append("Few shared descriptive keywords")

        # 6. Campus location overlap
        loc_overlap = lost_loc_tokens & found_loc_tokens
        if loc_overlap:
            score += 10
            evidence_for.append(f"Nearby campus location ({', '.join(sorted(loc_overlap)[:3])})")
        else:
            evidence_against.append("Different reported campus locations")

        # Clamp score to 0..100
        score = max(0, min(100, score))
        tier_label, tier_class = get_confidence_tier(score)

        # Build follow-up questions for Possible Lead (40-74) without leaking hidden_detail
        followups = []
        if tier_class == "possible":
            if not lost_brands:
                followups.append("What brand or logo is printed on your item?")
            if len(followups) < 2:
                followups.append(
                    "Are there any distinctive stickers, dents, keychains, or markings on it?"
                )

        if not evidence_for:
            evidence_for.append("No strong matching clues identified")
        if not evidence_against:
            evidence_against.append("No major contradictions found; verify unique details")

        if tier_class == "strong":
            reasoning = f"Strong overlap on {found['category'].lower()} attributes and descriptive clues."
        elif tier_class == "possible":
            reasoning = "Category and general traits align, but brand or unique marks need confirmation."
        else:
            reasoning = "Key details or category conflict with the lost item report."

        scored_matches.append(
            {
                "found_item": found,
                "score": score,
                "tier_label": tier_label,
                "tier_class": tier_class,
                "evidence_for": evidence_for[:4],
                "evidence_against": evidence_against[:4],
                "reasoning": reasoning,
                "followup_questions": followups[:2],
            }
        )

    scored_matches.sort(key=lambda m: m["score"], reverse=True)
    return scored_matches[:3]


def find_matches_for_lost_item(lost_item, found_items, extra_clues=""):
    """
    Match a lost item against open found items using the AI detective,
    falling back to deterministic keyword matching if the AI API fails.
    Returns (top_3_matches, used_fallback_bool).
    """
    if not found_items:
        return [], False

    try:
        matches = ai_match_items(lost_item, found_items, extra_clues=extra_clues)
        return matches, False
    except AIUnavailableError:
        matches = fallback_keyword_match(lost_item, found_items, extra_clues=extra_clues)
        return matches, True


# ---------------------------------------------------------------------------
# Ownership Verification Engine
# ---------------------------------------------------------------------------

def generate_verification_question(found_item):
    """Generate an ownership challenge question from hidden_detail without revealing the secret."""
    hidden = (found_item.get("hidden_detail") or "").strip()
    if not hidden:
        return ""

    prompt = (
        "You are a Campus Lost & Found Detective verifying ownership before releasing an item.\n"
        f"Item: {found_item.get('item_name', '')} ({found_item.get('category', '')})\n"
        f"Secret hidden detail (ONLY the real owner knows this): {hidden}\n\n"
        "Write ONE short, polite verification question asking the claimer to describe that secret detail "
        "WITHOUT revealing, quoting, or giving away the answer itself.\n"
        "Example: if hidden detail is 'blue cat sticker inside front pocket', ask: "
        "'Is there anything inside the front pocket? Please describe it.'\n"
        "Return ONLY the question text."
    )
    try:
        return call_gemini_api([{"text": prompt}], expect_json=False, timeout=15.0)
    except AIUnavailableError:
        # Safe generic fallback that never leaks hidden_detail
        return (
            f"Before claiming this {found_item.get('item_name', 'item')}, "
            "please describe the hidden personal detail, sticker, note, or mark inside/on it "
            "that only the true owner would know."
        )


def verify_ownership_answer(hidden_detail, question, user_answer):
    """Compare the claimer's answer against the hidden detail and return (verified, reason)."""
    answer = (user_answer or "").strip()
    if not answer:
        return False, "No verification answer was provided."

    prompt = (
        "You are a Campus Lost & Found Detective evaluating an ownership claim.\n"
        f"Verification Question Asked: {question}\n"
        f"Actual Secret Detail on Found Item: {hidden_detail}\n"
        f"Claimer's Answer: {answer}\n\n"
        "Decide if the claimer accurately knows the secret detail. Allow reasonable paraphrasing "
        "or partial accurate specifics, but reject vague guesses or contradictory answers.\n"
        'Return valid JSON: {"verified": true/false, "reason": "One short polite sentence explaining why."}'
    )

    try:
        result = call_gemini_api([{"text": prompt}], expect_json=True, timeout=15.0)
        verified = bool(result.get("verified", False))
        reason = str(result.get("reason", "")).strip() or (
            "Your description matches the hidden detail on file."
            if verified
            else "Your answer did not match the hidden detail recorded by the finder."
        )
        return verified, reason
    except AIUnavailableError:
        # Keyword-overlap fallback when AI is unavailable
        secret_tokens = _normalize_tokens(hidden_detail)
        answer_tokens = _normalize_tokens(answer)
        hits = secret_tokens & answer_tokens
        required_hits = 1 if len(secret_tokens) <= 3 else 2
        if len(hits) >= required_hits:
            return True, "Key details in your answer match the confidential record."
        return (
            False,
            "Your description did not include enough matching specifics from the hidden detail.",
        )


# ---------------------------------------------------------------------------
# Flask Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Home page and campus dashboard listing all lost and found items."""
    conn = get_db_connection()
    try:
        lost_items = [
            dict(row)
            for row in conn.execute(
                "SELECT * FROM items WHERE item_type = 'lost' ORDER BY id DESC"
            ).fetchall()
        ]
        found_items = [
            dict(row)
            for row in conn.execute(
                "SELECT * FROM items WHERE item_type = 'found' ORDER BY id DESC"
            ).fetchall()
        ]
    finally:
        conn.close()

    stats = {
        "lost_open": sum(1 for i in lost_items if i["status"] != "Claimed"),
        "found_open": sum(1 for i in found_items if i["status"] == "Open"),
        "claimed_total": sum(1 for i in found_items if i["status"] == "Claimed"),
    }
    return render_template(
        "index.html",
        lost_items=lost_items,
        found_items=found_items,
        stats=stats,
    )


@app.route("/report", methods=["GET", "POST"])
def report():
    """Shared report page for both Lost and Found items, switched by `type` parameter."""
    item_type = request.values.get("type", "lost").lower()
    if item_type not in ("lost", "found"):
        item_type = "lost"

    if request.method == "POST":
        item_name = request.form.get("item_name", "").strip()
        category = request.form.get("category", "").strip() or "Other"
        description = request.form.get("description", "").strip()
        color = request.form.get("color", "").strip()
        brand = request.form.get("brand", "").strip()
        location = request.form.get("location", "").strip()
        date_reported = request.form.get("date_reported", "").strip() or datetime.now().strftime("%Y-%m-%d")
        kept_at = request.form.get("kept_at", "").strip() if item_type == "found" else ""
        hidden_detail = request.form.get("hidden_detail", "").strip() if item_type == "found" else ""

        if not item_name:
            flash("Please enter an item name before submitting your report.", "error")
            return render_template(
                "report.html",
                item_type=item_type,
                categories=CATEGORIES,
                form_data=request.form,
                today=datetime.now().strftime("%Y-%m-%d"),
            )

        photo_filename = ""
        photo_analysis = ""
        uploaded = request.files.get("photo")
        if uploaded and uploaded.filename:
            try:
                photo_filename = save_uploaded_photo(uploaded)
                photo_path = os.path.join(UPLOAD_FOLDER, photo_filename)
                photo_analysis, analyzed_ok = analyze_item_photo(photo_path)
                if analyzed_ok and photo_analysis:
                    flash("Evidence photo analyzed by Vision AI.", "success")
                elif photo_filename:
                    flash("Photo saved! (Vision analysis skipped — AI unavailable)", "info")
            except ValueError as exc:
                flash(str(exc), "error")
                return render_template(
                    "report.html",
                    item_type=item_type,
                    categories=CATEGORIES,
                    form_data=request.form,
                    today=datetime.now().strftime("%Y-%m-%d"),
                )

        conn = get_db_connection()
        try:
            cursor = conn.execute(
                """
                INSERT INTO items (
                    item_type, item_name, category, description, color, brand,
                    location, date_reported, kept_at, hidden_detail,
                    photo_filename, photo_analysis, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Open')
                """,
                (
                    item_type,
                    item_name,
                    category,
                    description,
                    color,
                    brand,
                    location,
                    date_reported,
                    kept_at,
                    hidden_detail,
                    photo_filename,
                    photo_analysis,
                ),
            )
            conn.commit()
            new_id = cursor.lastrowid
        finally:
            conn.close()

        if item_type == "lost":
            flash("Lost item case opened! Running Detective Match Engine...", "success")
            return redirect(url_for("results", lost_id=new_id))

        flash("Found item logged to the campus evidence board. Thank you for helping!", "success")
        return redirect(url_for("index"))

    return render_template(
        "report.html",
        item_type=item_type,
        categories=CATEGORIES,
        form_data={},
        today=datetime.now().strftime("%Y-%m-%d"),
    )


@app.route("/results/<int:lost_id>", methods=["GET", "POST"])
def results(lost_id):
    """Case File results page showing top 3 matches, follow-up clues, and claim verification."""
    conn = get_db_connection()
    try:
        lost_row = conn.execute(
            "SELECT * FROM items WHERE id = ? AND item_type = 'lost'", (lost_id,)
        ).fetchone()
        if not lost_row:
            flash("Case file not found.", "error")
            return redirect(url_for("index"))
        lost_item = dict(lost_row)

        found_rows = conn.execute(
            "SELECT * FROM items WHERE item_type = 'found' AND status = 'Open' ORDER BY id DESC"
        ).fetchall()
        open_found_items = [dict(r) for r in found_rows]
        claimed_row = conn.execute(
            "SELECT * FROM items WHERE item_type = 'found' AND claimed_by_lost_id = ? LIMIT 1",
            (lost_id,),
        ).fetchone()
        claimed_found_item = dict(claimed_row) if claimed_row else None
    finally:
        conn.close()

    # Combine follow-up clues if user answered detective questions
    extra_clues = ""
    if request.method == "POST":
        answers = request.form.getlist("followup_answer")
        questions = request.form.getlist("followup_question")
        prev_clues = request.form.get("previous_clues", "").strip()
        new_parts = []
        for idx, ans in enumerate(answers):
            ans_clean = ans.strip()
            if ans_clean:
                q_text = questions[idx].strip() if idx < len(questions) else "Follow-up"
                new_parts.append(f"{q_text} -> {ans_clean}")
        combined = " | ".join(filter(None, [prev_clues, " | ".join(new_parts)]))
        extra_clues = combined
    else:
        extra_clues = request.args.get("clues", "").strip()

    matches, used_fallback = find_matches_for_lost_item(
        lost_item, open_found_items, extra_clues=extra_clues
    )

    # Mark lost item as 'Matched' when a Strong Lead (75+) is found while still Open
    if matches and matches[0]["score"] >= 75 and lost_item["status"] == "Open":
        conn = get_db_connection()
        try:
            conn.execute("UPDATE items SET status = 'Matched' WHERE id = ?", (lost_id,))
            conn.commit()
            lost_item["status"] = "Matched"
        finally:
            conn.close()

    # Check if a verification challenge is active for any found item in this session
    active_verification = session.get("active_verification")
    if active_verification and active_verification.get("lost_id") != lost_id:
        active_verification = None

    return render_template(
        "results.html",
        lost_item=lost_item,
        matches=matches,
        used_fallback=used_fallback,
        extra_clues=extra_clues,
        active_verification=active_verification,
        claimed_found_item=claimed_found_item,
    )


@app.route("/claim/<int:found_id>", methods=["POST"])
def claim_item(found_id):
    """Handle claiming a found item, running AI ownership verification if a hidden detail exists."""
    lost_id = request.form.get("lost_id", type=int)
    clues = request.form.get("clues", "").strip()
    user_answer = request.form.get("verification_answer", "").strip()

    conn = get_db_connection()
    try:
        found_row = conn.execute(
            "SELECT * FROM items WHERE id = ? AND item_type = 'found'", (found_id,)
        ).fetchone()
    finally:
        conn.close()

    if not found_row:
        flash("That found item could not be located.", "error")
        return redirect(url_for("index"))

    found_item = dict(found_row)
    if found_item["status"] == "Claimed":
        flash("This item has already been claimed.", "info")
        return redirect(url_for("results", lost_id=lost_id) if lost_id else url_for("index"))

    hidden_detail = (found_item.get("hidden_detail") or "").strip()

    # Case A: No hidden detail -> allow direct claim immediately
    if not hidden_detail:
        _mark_items_claimed(found_id, lost_id)
        session.pop("active_verification", None)
        pickup = found_item.get("kept_at") or "Campus Lost & Found Desk"
        flash(
            f"Item claimed! Please pick up '{found_item['item_name']}' at: {pickup}.",
            "success",
        )
        return redirect(url_for("results", lost_id=lost_id, clues=clues) if lost_id else url_for("index"))

    # Case B: Item has a hidden detail -> start or evaluate ownership verification
    v_state = session.get("active_verification")
    if not v_state or v_state.get("found_id") != found_id:
        question = generate_verification_question(found_item)
        session["active_verification"] = {
            "found_id": found_id,
            "found_name": found_item["item_name"],
            "lost_id": lost_id,
            "question": question,
            "attempts": 0,
            "locked": False,
            "last_feedback": "",
        }
        return redirect(url_for("results", lost_id=lost_id, clues=clues) if lost_id else url_for("index"))

    # Block further attempts after 2 failed tries (initial + 1 retry)
    if v_state.get("locked") or v_state.get("attempts", 0) >= 2:
        flash(
            "Verification attempts exhausted for this item. Please visit the Campus Lost & Found desk in person with ID.",
            "error",
        )
        return redirect(url_for("results", lost_id=lost_id, clues=clues) if lost_id else url_for("index"))

    verified, reason = verify_ownership_answer(
        hidden_detail, v_state["question"], user_answer
    )

    if verified:
        _mark_items_claimed(found_id, lost_id)
        session.pop("active_verification", None)
        pickup = found_item.get("kept_at") or "Campus Lost & Found Desk"
        flash(
            f"Ownership verified! ({reason}) Pick up '{found_item['item_name']}' at: {pickup}.",
            "success",
        )
        return redirect(url_for("results", lost_id=lost_id, clues=clues) if lost_id else url_for("index"))

    # Not verified: allow 1 retry (attempts goes 0 -> 1 -> 2)
    attempts = v_state.get("attempts", 0) + 1
    v_state["attempts"] = attempts
    v_state["last_feedback"] = reason
    if attempts >= 2:
        v_state["locked"] = True
        flash(
            f"Ownership not verified: {reason} No retries left — please visit {found_item.get('kept_at') or 'the Lost & Found desk'} with student ID.",
            "error",
        )
    else:
        flash(
            f"Not verified yet: {reason} You have 1 retry remaining.",
            "error",
        )
    session["active_verification"] = v_state
    return redirect(url_for("results", lost_id=lost_id, clues=clues) if lost_id else url_for("index"))


@app.route("/claim/cancel", methods=["POST"])
def cancel_claim_verification():
    """Dismiss the active ownership verification challenge."""
    lost_id = request.form.get("lost_id", type=int)
    clues = request.form.get("clues", "").strip()
    session.pop("active_verification", None)
    return redirect(url_for("results", lost_id=lost_id, clues=clues) if lost_id else url_for("index"))


def _mark_items_claimed(found_id, lost_id=None):
    """Mark the found item (and optional matching lost item) as Claimed in SQLite."""
    conn = get_db_connection()
    try:
        conn.execute(
            "UPDATE items SET status = 'Claimed', claimed_by_lost_id = ? WHERE id = ?",
            (lost_id, found_id),
        )
        if lost_id:
            conn.execute("UPDATE items SET status = 'Claimed' WHERE id = ?", (lost_id,))
        conn.commit()
    finally:
        conn.close()


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    """Serve uploaded item photos safely without requiring a static folder."""
    return send_from_directory(UPLOAD_FOLDER, filename)


@app.errorhandler(404)
def page_not_found(_error):
    """Friendly 404 handler."""
    flash("That case file or page could not be found.", "error")
    return redirect(url_for("index"))


@app.errorhandler(413)
def file_too_large(_error):
    """Friendly handler for oversized photo uploads."""
    flash("Uploaded photo is too large (max 8 MB). Please choose a smaller image.", "error")
    return redirect(url_for("report"))


@app.errorhandler(500)
def internal_error(_error):
    """Friendly 500 handler so raw stack traces are never shown to users."""
    flash("Something went wrong on our end. Please try again.", "error")
    return redirect(url_for("index"))


# Initialize DB and seed sample items on startup
init_db()
seed_sample_data()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
