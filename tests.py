"""
Test suite for Lost & Found Detective matching engine.
Evaluates 8 lost/found test cases (5 true matches + 3 near-misses),
prints "Correct top match in X of 8 cases", and saves detailed output to results.txt.
"""

import os
from app import find_matches_for_lost_item


def build_test_dataset():
    """Return a candidate pool of found items and 8 lost/found evaluation cases."""
    found_pool = [
        # Found targets for the 5 true matches
        {
            "id": 101,
            "item_name": "Black North Face Borealis Backpack",
            "category": "Backpack",
            "color": "Black",
            "brand": "The North Face",
            "location": "Science Hall Room 204",
            "date_reported": "2026-12-08",
            "description": "28L black nylon backpack with padded laptop sleeve and braided paracord zipper pulls.",
            "photo_analysis": "Black North Face backpack with dual compartments and side mesh pockets.",
        },
        {
            "id": 102,
            "item_name": "Brown Fossil Leather Bifold Wallet",
            "category": "Wallet",
            "color": "Brown",
            "brand": "Fossil",
            "location": "Main Library 3rd Floor",
            "date_reported": "2026-12-08",
            "description": "Chestnut brown leather bifold wallet with contrast stitching and campus cafe receipts.",
            "photo_analysis": "Brown leather bifold wallet with visible Fossil embossing.",
        },
        {
            "id": 103,
            "item_name": "Teal Hydro Flask 32oz Water Bottle",
            "category": "Water Bottle",
            "color": "Teal",
            "brand": "Hydro Flask",
            "location": "Recreation Center Gym",
            "date_reported": "2026-12-09",
            "description": "32oz wide-mouth teal stainless bottle with black straw lid and mountain sticker.",
            "photo_analysis": "Teal insulated bottle with straw lid and mountain decal.",
        },
        {
            "id": 104,
            "item_name": "Blue Apple iPhone 15 in Clear MagSafe Case",
            "category": "Electronics",
            "color": "Blue",
            "brand": "Apple",
            "location": "Student Union Food Court",
            "date_reported": "2026-12-09",
            "description": "Blue iPhone 15 smartphone with clear magnetic ring case and hairline scratch near speaker.",
            "photo_analysis": "Blue Apple smartphone in transparent MagSafe case.",
        },
        {
            "id": 105,
            "item_name": "Silver Schlage Keyring with Bike Key & RFID Fob",
            "category": "Keys",
            "color": "Silver",
            "brand": "Schlage",
            "location": "Engineering Building Bike Rack",
            "date_reported": "2026-12-07",
            "description": "Silver split keyring with two brass dorm keys, U-lock bike key, and black campus RFID fob.",
            "photo_analysis": "Keyring holding three metal keys and a black campus fob.",
        },
        # Found distractors for the 3 near-misses (same category & color, different brand/model/details)
        {
            "id": 201,
            "item_name": "Black JanSport Big Student Backpack",
            "category": "Backpack",
            "color": "Black",
            "brand": "JanSport",
            "location": "Arts Annex",
            "date_reported": "2026-12-05",
            "description": "Black canvas JanSport backpack with brown suede bottom and twin front pouches.",
            "photo_analysis": "Black JanSport daypack with suede base and double front pockets.",
        },
        {
            "id": 202,
            "item_name": "Teal Yeti Rambler 20oz Tumbler",
            "category": "Water Bottle",
            "color": "Teal",
            "brand": "Yeti",
            "location": "Campus Stadium",
            "date_reported": "2026-12-06",
            "description": "20oz teal Yeti stainless coffee tumbler with magnetic slider lid.",
            "photo_analysis": "Teal 20oz Yeti cup with clear magnetic slider top.",
        },
        {
            "id": 203,
            "item_name": "Blue Samsung Galaxy S24 in Clear Case",
            "category": "Electronics",
            "color": "Blue",
            "brand": "Samsung",
            "location": "Parking Lot C",
            "date_reported": "2026-12-06",
            "description": "Blue Samsung Galaxy Android phone in a plain clear silicone case.",
            "photo_analysis": "Blue Android smartphone with triple vertical cameras in clear case.",
        },
    ]

    test_cases = [
        # 5 True Matches
        {
            "case_num": 1,
            "kind": "true_match",
            "expected_found_id": 101,
            "lost_item": {
                "id": 1,
                "item_name": "Black North Face Backpack",
                "category": "Backpack",
                "color": "Black",
                "brand": "The North Face",
                "location": "Science Hall Room 204",
                "date_reported": "2026-12-08",
                "description": "Black nylon North Face backpack with padded laptop sleeve and paracord zipper pulls.",
                "photo_analysis": "",
            },
        },
        {
            "case_num": 2,
            "kind": "true_match",
            "expected_found_id": 102,
            "lost_item": {
                "id": 2,
                "item_name": "Brown Fossil Leather Wallet",
                "category": "Wallet",
                "color": "Brown",
                "brand": "Fossil",
                "location": "Main Library 3rd Floor",
                "date_reported": "2026-12-08",
                "description": "Chestnut brown leather bifold Fossil wallet with contrast stitching.",
                "photo_analysis": "",
            },
        },
        {
            "case_num": 3,
            "kind": "true_match",
            "expected_found_id": 103,
            "lost_item": {
                "id": 3,
                "item_name": "Teal Hydro Flask 32oz Bottle",
                "category": "Water Bottle",
                "color": "Teal",
                "brand": "Hydro Flask",
                "location": "Recreation Center Gym",
                "date_reported": "2026-12-09",
                "description": "32oz teal insulated Hydro Flask with black straw lid and mountain sticker.",
                "photo_analysis": "",
            },
        },
        {
            "case_num": 4,
            "kind": "true_match",
            "expected_found_id": 104,
            "lost_item": {
                "id": 4,
                "item_name": "Blue iPhone 15 Clear Case",
                "category": "Electronics",
                "color": "Blue",
                "brand": "Apple",
                "location": "Student Union Food Court",
                "date_reported": "2026-12-09",
                "description": "Blue Apple iPhone 15 in a clear MagSafe ring case with a scratch near speaker.",
                "photo_analysis": "",
            },
        },
        {
            "case_num": 5,
            "kind": "true_match",
            "expected_found_id": 105,
            "lost_item": {
                "id": 5,
                "item_name": "Silver Keyring with Bike Key & Fob",
                "category": "Keys",
                "color": "Silver",
                "brand": "Schlage",
                "location": "Engineering Building Bike Rack",
                "date_reported": "2026-12-07",
                "description": "Silver keyring with brass dorm keys, U-lock bike key, and black campus RFID fob.",
                "photo_analysis": "",
            },
        },
        # 3 Near-Misses (same category & color, but different brand/model/size)
        {
            "case_num": 6,
            "kind": "near_miss",
            "distractor_id": 201,
            "lost_item": {
                "id": 6,
                "item_name": "Black Herschel Classic Backpack",
                "category": "Backpack",
                "color": "Black",
                "brand": "Herschel",
                "location": "Humanities Building",
                "date_reported": "2026-12-09",
                "description": "Black Herschel canvas backpack with striped fabric lining and gold metal zippers.",
                "photo_analysis": "",
            },
        },
        {
            "case_num": 7,
            "kind": "near_miss",
            "distractor_id": 202,
            "lost_item": {
                "id": 7,
                "item_name": "Teal Nalgene 32oz Plastic Bottle",
                "category": "Water Bottle",
                "color": "Teal",
                "brand": "Nalgene",
                "location": "Biology Lab",
                "date_reported": "2026-12-09",
                "description": "32oz translucent teal Nalgene wide-mouth plastic bottle with screw loop cap.",
                "photo_analysis": "",
            },
        },
        {
            "case_num": 8,
            "kind": "near_miss",
            "distractor_id": 203,
            "lost_item": {
                "id": 8,
                "item_name": "Blue Google Pixel 8 Smartphone",
                "category": "Electronics",
                "color": "Blue",
                "brand": "Google",
                "location": "North Dormitory Lobby",
                "date_reported": "2026-12-09",
                "description": "Blue Google Pixel phone with horizontal camera bar and fabric green case.",
                "photo_analysis": "",
            },
        },
    ]

    return found_pool, test_cases


def run_matching_tests():
    """Run all 8 test cases, print results, and save the full report to results.txt."""
    found_pool, test_cases = build_test_dataset()
    correct_count = 0
    lines = [
        "LOST & FOUND DETECTIVE — MATCHING EVALUATION REPORT",
        "=" * 60,
        "",
    ]

    for case in test_cases:
        lost = case["lost_item"]
        matches, used_fallback = find_matches_for_lost_item(lost, found_pool)
        top = matches[0] if matches else None
        engine_mode = "Fallback Keyword Matcher" if used_fallback else "AI Detective Matcher"

        if case["kind"] == "true_match":
            is_correct = (
                top is not None
                and top["found_item"]["id"] == case["expected_found_id"]
                and top["score"] >= 75
            )
            expectation = f"Expected Found #{case['expected_found_id']} as Strong Lead (75+)"
        else:
            # Near-miss passes when no candidate is falsely promoted to Strong Lead (75+)
            is_correct = top is None or top["score"] < 75
            expectation = "Expected NO false Strong Lead (< 75) on near-miss"

        if is_correct:
            correct_count += 1

        status_str = "PASS" if is_correct else "FAIL"
        top_name = top["found_item"]["item_name"] if top else "None"
        top_id = top["found_item"]["id"] if top else "-"
        top_score = top["score"] if top else 0
        top_tier = top["tier_label"] if top else "None"

        lines.extend(
            [
                f"Case {case['case_num']} [{case['kind'].upper()}] — {status_str} ({engine_mode})",
                f"  Lost Item : {lost['item_name']} ({lost['color']}, {lost['brand']})",
                f"  Top Match : #{top_id} {top_name} — {top_score}/100 ({top_tier})",
                f"  Check     : {expectation}",
                f"  Reasoning : {top['reasoning'] if top else 'N/A'}",
                f"  For       : {', '.join(top['evidence_for']) if top else 'N/A'}",
                f"  Against   : {', '.join(top['evidence_against']) if top else 'N/A'}",
                "",
            ]
        )

    summary_line = f"Correct top match in {correct_count} of 8 cases"
    lines.append("=" * 60)
    lines.append(summary_line)

    report_text = "\n".join(lines)
    print(report_text)

    results_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.txt")
    with open(results_path, "w", encoding="utf-8") as f:
        f.write(report_text + "\n")

    return correct_count


if __name__ == "__main__":
    run_matching_tests()
