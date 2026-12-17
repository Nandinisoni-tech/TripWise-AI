import os
import json
import time
import logging
import requests
from functools import lru_cache
from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from budget import calculate_budget

load_dotenv()

logger = logging.getLogger("travel_planner")

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("Gemini API key not found.")

client = genai.Client(api_key=api_key)


# Attraction Image Retrieval

@lru_cache(maxsize=256)
def get_attraction_image(place, destination):

    url = "https://en.wikipedia.org/w/api.php"

    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": f"{place} {destination}",
        "gsrnamespace": 0,
        "gsrlimit": 1,
        "prop": "pageimages",
        "piprop": "thumbnail",
        "pithumbsize": 800,
        "pilicense": "free",
        "format": "json"
    }

    headers = {
        "User-Agent": "AITravelPlanner/1.0 (Educational travel planning project)"
    }

    try:

        response = requests.get(
            url,
            params=params,
            headers=headers,
            timeout=8
        )

        response.raise_for_status()

        data = response.json()

        pages = data.get("query", {}).get("pages", {})

        for page in pages.values():

            thumbnail = page.get("thumbnail", {})

            image_url = thumbnail.get("source")

            if image_url:
                return image_url

        return None

    except (requests.RequestException, ValueError):

        return None


# Travel Plan Validation

def validate_travel_plan(travel_plan, days, user_budget):

    if not isinstance(travel_plan, dict):
        raise ValueError("Invalid travel plan format.")

    required_fields = [
        "destination",
        "trip_summary",
        "itinerary",
        "budget",
        "disclaimer"
    ]

    for field in required_fields:
        if field not in travel_plan:
            raise ValueError(f"Missing field: {field}")

    for field in ["destination", "trip_summary", "disclaimer"]:
        if (
            not isinstance(travel_plan[field], str)
            or not travel_plan[field].strip()
        ):
            raise ValueError(f"Invalid field: {field}")

    itinerary = travel_plan["itinerary"]

    if not isinstance(itinerary, list):
        raise ValueError("Invalid itinerary format.")

    if len(itinerary) != days:
        raise ValueError("Incorrect number of itinerary days.")

    for day_number, day in enumerate(itinerary, start=1):

        if not isinstance(day, dict):
            raise ValueError("Invalid day format.")

        if type(day.get("day")) is not int or day["day"] != day_number:
            raise ValueError("Incorrect itinerary day number.")

        if not isinstance(day.get("title"), str) or not day["title"].strip():
            raise ValueError(f"Missing title for Day {day_number}")

        for period in ["morning", "afternoon", "evening"]:

            activities = day.get(period)

            if not isinstance(activities, list) or not activities:
                raise ValueError(
                    f"Missing {period} activities for Day {day_number}"
                )

            for activity in activities:

                if not isinstance(activity, dict):
                    raise ValueError("Invalid activity format.")

                for field in ["place", "description"]:

                    if (
                        not isinstance(activity.get(field), str)
                        or not activity[field].strip()
                    ):
                        raise ValueError(
                            f"Invalid activity {field}."
                        )

    budget_data = travel_plan["budget"]

    if not isinstance(budget_data, dict):
        raise ValueError("Invalid budget format.")

    required_categories = {
        "accommodation",
        "food",
        "local_transportation",
        "sightseeing_and_activities"
    }

    if set(budget_data.keys()) != required_categories:
        raise ValueError("Incorrect budget categories.")

    calculate_budget(budget_data, user_budget)

    return travel_plan


# Gemini Travel Plan Generation

def generate_travel_plan(destination, days, budget, interests):

    prompt = f"""
    You are a professional travel planner.

    Create a personalized travel plan using these preferences:

    Destination: {destination}
    Trip Duration: {days} days
    Total Budget: INR {budget}
    Travel Interests: {", ".join(interests)}

    Requirements:
    - Generate an itinerary for exactly {days} days.
    - Include morning, afternoon and evening activities.
    - Recommend relevant tourist attractions.
    - Provide short descriptions of recommended places.
    - Consider the user's interests and budget.
    - Assume the trip is for one traveler.
    - Estimate expenses in INR for the entire trip.
    - Exclude intercity transportation expenses.
    - Use exactly four expense categories.
    - All expense values must be non-negative numbers.
    - Provide realistic estimates even if they exceed the budget.
    - Do not calculate total expenses, remaining budget
      or budget utilization percentage.
    - Do not provide Markdown formatting.

    Return the response in the following JSON structure:

    {{
        "destination": "Destination name",
        "trip_summary": "Short overview of the trip",
        "itinerary": [
            {{
                "day": 1,
                "title": "Day title",
                "morning": [
                    {{
                        "place": "Place name",
                        "description": "Short description"
                    }}
                ],
                "afternoon": [
                    {{
                        "place": "Place name",
                        "description": "Short description"
                    }}
                ],
                "evening": [
                    {{
                        "place": "Place name",
                        "description": "Short description"
                    }}
                ]
            }}
        ],
        "budget": {{
            "accommodation": 0,
            "food": 0,
            "local_transportation": 0,
            "sightseeing_and_activities": 0
        }},
        "disclaimer": "All prices are AI-generated estimates and not verified real-time prices. Intercity transportation expenses are excluded."
    }}
    """

    return _request_travel_plan(prompt, days, budget)


# Gemini Request and Validation

# Primary model first, then fallbacks with separate capacity, used when the
# primary is overloaded (503 "high demand") or rate limited.
MODEL_ATTEMPTS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
]

TRANSIENT_CODES = {429, 500, 502, 503, 504}


def _request_travel_plan(prompt, days, budget):

    last_error = None

    for attempt, model in enumerate(MODEL_ATTEMPTS):

        if attempt:
            time.sleep(attempt)     # short backoff: 1s, 2s, 3s

        try:

            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config={
                    "response_mime_type": "application/json"
                }
            )

        except genai_errors.APIError as e:
            if getattr(e, "code", None) in TRANSIENT_CODES:
                logger.warning("Gemini %s attempt %d: %s %s",
                               model, attempt + 1, e.code, e.status)
                last_error = RuntimeError(f"Gemini API Error: {e.code} {e.status}")
                continue
            raise RuntimeError(f"Gemini API Error: {e.code} {e.status}") from e

        except Exception as e:      # network errors, timeouts
            logger.warning("Gemini %s attempt %d: %s",
                           model, attempt + 1, type(e).__name__)
            last_error = RuntimeError(f"Gemini connection error: {type(e).__name__}")
            continue

        try:

            if not response.text:
                raise ValueError("Gemini returned an empty response.")

            try:
                travel_plan = json.loads(response.text)
            except json.JSONDecodeError as e:
                raise ValueError("Invalid JSON response from Gemini.") from e

            return validate_travel_plan(travel_plan, days, budget)

        except ValueError as e:     # malformed plan: ask again
            logger.warning("Gemini %s attempt %d: invalid plan (%s)",
                           model, attempt + 1, e)
            last_error = e

    raise last_error


# Gemini Budget Optimization

def optimize_travel_plan(original_plan, days, budget, interests):

    prompt = f"""
    You are a professional budget travel planner.

    The following travel plan exceeds the traveler's budget of INR {budget}.
    Revise it into a more affordable plan.

    Original plan (JSON):
    {json.dumps(original_plan)}

    Requirements:
    - Keep the destination "{original_plan['destination']}" unchanged.
    - Keep exactly {days} days with morning, afternoon and evening activities.
    - Keep the travel interests: {", ".join(interests)}.
    - Suggest affordable accommodation (hostels, budget hotels, guesthouses).
    - Suggest cheaper local transportation (public transport, shared rides, walking).
    - Suggest economical food options (local eateries, street food).
    - Prefer free or low-cost attractions and activities.
    - Mention the budget-saving choice in each activity description.
    - Assume the trip is for one traveler.
    - Estimate realistic expenses in INR for the entire trip.
    - Do not force the estimates to fit the budget if that is unrealistic.
    - Exclude intercity transportation expenses.
    - Do not calculate totals, savings or percentages.
    - Do not provide Markdown formatting.

    Return JSON with exactly the same structure and keys as the original plan:
    destination, trip_summary, itinerary, budget (accommodation, food,
    local_transportation, sightseeing_and_activities) and disclaimer.
    """

    return _request_travel_plan(prompt, days, budget)


# Test Attraction Image Retrieval

if __name__ == "__main__":

    test_places = [
        ("Hawa Mahal", "Jaipur"),
        ("Taj Mahal", "Agra"),
        ("Calangute Beach", "Goa")
    ]

    for place, destination in test_places:

        image_url = get_attraction_image(place, destination)

        print(f"\nAttraction: {place}")

        if image_url:

            print("Image retrieved successfully!")
            print(image_url)

        else:

            print("Image not available.")