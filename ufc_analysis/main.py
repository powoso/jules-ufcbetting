import requests
from bs4 import BeautifulSoup
import re
from datetime import datetime
import sys
import argparse

class FighterScraper:
    def __init__(self):
        self.base_url = "http://ufcstats.com/statistics/fighters/search"

    def search_fighter(self, query):
        # Try both the query and the last name if query has multiple words
        queries_to_try = [query]
        if " " in query:
            queries_to_try.append(query.split()[-1])

        all_results = []

        for q in queries_to_try:
            url = f"{self.base_url}?query={q}"
            try:
                response = requests.get(url)
                response.raise_for_status()
            except Exception as e:
                print(f"Error searching fighter: {e}")
                continue

            soup = BeautifulSoup(response.content, "html.parser")
            rows = soup.find_all("tr", class_="b-statistics__table-row")

            if len(rows) > 0:
                for row in rows[1:]:
                    cols = row.find_all("td")
                    if len(cols) >= 2:
                        first_name_link = cols[0].find("a")
                        last_name_link = cols[1].find("a")
                        if first_name_link and last_name_link:
                            first_name = first_name_link.text.strip()
                            last_name = last_name_link.text.strip()
                            full_name = f"{first_name} {last_name}"
                            nickname = cols[2].text.strip()
                            details_url = first_name_link["href"]

                            all_results.append({
                                "name": full_name,
                                "nickname": nickname,
                                "url": details_url
                            })

        # Deduplicate results based on URL
        unique_results = {r['url']: r for r in all_results}.values()

        # Filter results to find best match
        best_match = []
        for r in unique_results:
            if r['name'].lower() == query.lower():
                return [r] # Exact match
            if query.lower() in r['name'].lower():
                best_match.append(r)

        return best_match if best_match else list(unique_results)

    def get_fighter_details(self, url):
        try:
            response = requests.get(url)
            response.raise_for_status()
        except Exception as e:
            print(f"Error fetching details: {e}")
            return {}

        soup = BeautifulSoup(response.content, "html.parser")
        fighter_data = {}

        name_elem = soup.find("span", class_="b-content__title-highlight")
        if name_elem:
            fighter_data["name"] = name_elem.text.strip()

        stats_boxes = soup.find_all("div", class_="b-list__info-box")
        for box in stats_boxes:
            items = box.find_all("li", class_="b-list__box-list-item")
            for item in items:
                title_tag = item.find("i", class_="b-list__box-item-title")
                if title_tag:
                    title = title_tag.text.strip().replace(":", "")
                    value = item.text.replace(title_tag.text, "").strip()
                    fighter_data[title] = value

        return fighter_data

def get_best_fight_odds(fighter_name):
    url = "https://www.bestfightodds.com/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
    except Exception as e:
        print(f"Error fetching odds: {e}")
        return None

    soup = BeautifulSoup(response.content, "html.parser")

    # Try searching for the full name first
    fighter_elements = soup.find_all(string=re.compile(re.escape(fighter_name), re.IGNORECASE))

    if not fighter_elements:
        last_name = fighter_name.split()[-1]
        if len(last_name) > 3:
             fighter_elements = soup.find_all(string=re.compile(re.escape(last_name), re.IGNORECASE))

    if not fighter_elements:
        return None

    for el in fighter_elements:
        row = el.find_parent("tr")
        if row:
            odds_cells = row.find_all("td")
            odds_values = []
            for cell in odds_cells:
                text = cell.get_text().strip()
                match = re.search(r'([+-]?\d{3,})', text)
                if match:
                    val = int(match.group(1))
                    if abs(val) >= 100:
                        odds_values.append(val)

            if odds_values:
                return max(odds_values)
    return None

def parse_dob_age(dob_str):
    if not dob_str or dob_str == "--":
        return 30
    try:
        dob = datetime.strptime(dob_str, "%b %d, %Y")
        age = (datetime.now() - dob).days // 365
        return age
    except:
        return 30

def predict_fight(fighter_a_details, fighter_b_details):
    score_a = 0
    score_b = 0
    details = []

    # 1. Reach
    try:
        reach_a = float(fighter_a_details.get("Reach", "0").replace('"', ''))
        reach_b = float(fighter_b_details.get("Reach", "0").replace('"', ''))
        if reach_a > reach_b:
            score_a += 1
            details.append(f"Reach Advantage: {fighter_a_details['name']} (+{reach_a - reach_b}\")")
        elif reach_b > reach_a:
            score_b += 1
            details.append(f"Reach Advantage: {fighter_b_details['name']} (+{reach_b - reach_a}\")")
    except:
        pass

    # 2. Striking (SLpM - SApM)
    try:
        slpm_a = float(fighter_a_details.get("SLpM", 0))
        sapm_a = float(fighter_a_details.get("SApM", 0))
        diff_a = slpm_a - sapm_a

        slpm_b = float(fighter_b_details.get("SLpM", 0))
        sapm_b = float(fighter_b_details.get("SApM", 0))
        diff_b = slpm_b - sapm_b

        if diff_a > diff_b:
            score_a += 2
            details.append(f"Better Striking Differential: {fighter_a_details['name']} ({diff_a:.2f} vs {diff_b:.2f})")
        else:
            score_b += 2
            details.append(f"Better Striking Differential: {fighter_b_details['name']} ({diff_b:.2f} vs {diff_a:.2f})")
    except:
        pass

    # 3. Grappling Activity (TD Avg + Sub Avg)
    try:
        g_a = float(fighter_a_details.get("TD Avg.", 0)) + float(fighter_a_details.get("Sub. Avg.", 0))
        g_b = float(fighter_b_details.get("TD Avg.", 0)) + float(fighter_b_details.get("Sub. Avg.", 0))

        if g_a > g_b:
            score_a += 1
            details.append(f"More Active Grappler: {fighter_a_details['name']}")
        elif g_b > g_a:
            score_b += 1
            details.append(f"More Active Grappler: {fighter_b_details['name']}")
    except:
        pass

    # 4. Age
    age_a = parse_dob_age(fighter_a_details.get("DOB"))
    age_b = parse_dob_age(fighter_b_details.get("DOB"))

    if age_a < age_b:
        score_a += 1
        details.append(f"Youth Advantage: {fighter_a_details['name']} ({age_a} vs {age_b})")
    elif age_b < age_a:
        score_b += 1
        details.append(f"Youth Advantage: {fighter_b_details['name']} ({age_b} vs {age_a})")

    total_score = score_a + score_b
    if total_score == 0:
        prob_a = 0.5
    else:
        prob_a = score_a / total_score

    prob_b = 1 - prob_a

    return {
        "prob_a": prob_a,
        "prob_b": prob_b,
        "details": details
    }

def convert_odds_to_probability(american_odds):
    if not american_odds:
        return 0.0
    if american_odds > 0:
        return 100 / (american_odds + 100)
    else:
        return (-american_odds) / ((-american_odds) + 100)

def main():
    parser = argparse.ArgumentParser(description="UFC Fight Analyzer & Odds Comparator")
    parser.add_argument("fighter1", type=str, help="Name of Fighter 1")
    parser.add_argument("fighter2", type=str, help="Name of Fighter 2")
    args = parser.parse_args()

    scraper = FighterScraper()

    print(f"Searching for {args.fighter1}...")
    f1_results = scraper.search_fighter(args.fighter1)
    if not f1_results:
        print(f"Fighter not found: {args.fighter1}")
        return
    f1_details = scraper.get_fighter_details(f1_results[0]["url"])
    print(f"Found: {f1_details['name']}")

    print(f"Searching for {args.fighter2}...")
    f2_results = scraper.search_fighter(args.fighter2)
    if not f2_results:
        print(f"Fighter not found: {args.fighter2}")
        return
    f2_details = scraper.get_fighter_details(f2_results[0]["url"])
    print(f"Found: {f2_details['name']}")

    print("\n--- Model Prediction ---")
    prediction = predict_fight(f1_details, f2_details)
    prob_a = prediction["prob_a"]
    prob_b = prediction["prob_b"]

    print(f"{f1_details['name']}: {prob_a:.1%}")
    print(f"{f2_details['name']}: {prob_b:.1%}")
    for d in prediction["details"]:
        print(f"  - {d}")

    print("\n--- Market Odds Analysis ---")
    odds_a = get_best_fight_odds(f1_details['name'])
    odds_b = get_best_fight_odds(f2_details['name'])

    print(f"{f1_details['name']} Best Odds: {odds_a if odds_a else 'N/A'}")
    print(f"{f2_details['name']} Best Odds: {odds_b if odds_b else 'N/A'}")

    if odds_a and odds_b:
        market_prob_a = convert_odds_to_probability(odds_a)
        market_prob_b = convert_odds_to_probability(odds_b)

        print(f"\nImplied Market Probability:")
        print(f"{f1_details['name']}: {market_prob_a:.1%}")
        print(f"{f2_details['name']}: {market_prob_b:.1%}")

        edge_a = prob_a - market_prob_a
        edge_b = prob_b - market_prob_b

        print(f"\n--- Value Bet Assessment ---")
        if edge_a > 0.05:
            print(f"✅ VALUE BET: {f1_details['name']} (Edge: {edge_a:.1%})")
        elif edge_b > 0.05:
            print(f"✅ VALUE BET: {f2_details['name']} (Edge: {edge_b:.1%})")
        else:
            print("No significant value found relative to market.")
    else:
        print("\nCould not find odds for both fighters to calculate market probability.")

if __name__ == "__main__":
    main()
