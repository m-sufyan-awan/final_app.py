# FoodBridge

A small Streamlit demo board for surplus food. Restaurants and bakeries post food
that is left over; local welfare organizations accept it; volunteers collect and
deliver it, and the whole trail is logged in a local SQLite database.

This is a **demo project**. The organizations, requests and sample data are
hard-coded or seeded by hand - they are not real partners.

## Problem

Good surplus food from kitchens and bakeries is thrown away every day, while
welfare organizations nearby cannot find it in time. There is no simple shared
board for "food available now, here, until this time", and no record of who
picked it up and dropped it off.

## Solution

FoodBridge is one small board that closes that loop:

1. A donor posts the surplus food with an area and a pickup deadline.
2. A welfare organization with enough capacity accepts the donation. The person
   chooses the organization by hand - there is no automated matching.
3. A volunteer collects the food using a 4-digit pickup code and marks it
   delivered. Every step is written to a history trail.

## Features that actually work

- **Donate food** - create a donation (donor, category, quantity, area, deadline,
  storage, allergens). Publishing generates a 4-digit pickup code.
- **Request food** - an organization can post a request for a number of meals.
- **Matching** - lists available donations that have not expired, shows the time
  left, and requires a manual food-safety checkbox before a person can accept a
  donation for an organization that has enough capacity.
- **Tracking** - a status progress bar plus volunteer assignment, pickup-code
  confirmation and delivery confirmation, with the full history under each item.
- **Impact** - live counts (total donations, pending pickups, completed
  deliveries, meals delivered) and three charts (by status, by area, by food
  category) built only from the donations stored in the database.
- **AI Food Assistant** (optional) - in the Donate food tab you can describe the
  surplus food in English or Roman Urdu; Gemini extracts category, quantity, area,
  deadline and allergens into the form. You can edit everything and nothing is
  saved until you press Publish. The assistant only extracts text: it is never
  asked to, and never does, judge whether food is safe to eat.

### What the AI assistant is not

- It does not decide anything about food safety, freshness or fitness to eat.
- Allergen text is only what the sender described; it is not verified and is not
  a safety guarantee.
- It does not match organizations automatically; a person still chooses.
- If there is no `GEMINI_API_KEY` or the Gemini call fails, the app shows a short
  message and the manual form keeps working exactly as before.

## How to run

```bash
# from the foodbridge-ai folder
python -m venv venv
venv\Scripts\activate            # Windows
pip install streamlit pandas google-genai

streamlit run final_app.py --server.port 8502
```

Open http://localhost:8502

To enable the AI Food Assistant, create a `.env` file next to `final_app.py`
(the file is already listed in `.gitignore`):

```
GEMINI_API_KEY=your-key-here
# optional, defaults to gemini-flash-latest with a gemini-2.5-flash fallback
GEMINI_MODEL=gemini-flash-latest
```

Without a key the assistant is simply disabled and the rest of the app works
normally.

## Demo data note

- The database is the local file `final.db`. The app creates the tables if they
  do not exist; the schema is fixed and was not changed for this release.
- Organizations in `ORGS` are hard-coded samples (`Demo Welfare A/B/C`) and are
  labelled **DEMO** in the interface. The sample request rows and any donations
  are demonstration data only.
- There are no partner logos, verification badges or invented statistics
  anywhere in the app. Every number and chart is computed from `final.db`.
- The hero photo is a free-licensed Unsplash image, credited in
  `assets/CREDITS.md`.

## Future plans

- Donor and organization accounts with a real login.
- Notifications (email or WhatsApp) when a matching donation appears.
- Map picker for pickup areas instead of a fixed list.
- Export the impact figures to CSV.
- Human review of AI allergens, and a real food-safety checklist per donation.
- Automated tests wired into CI.

## Files

- `final_app.py` - the app.
- `final_app_backup.py` - the previous version of the app.
- `final.db` - the SQLite database.
- `assets/food-donation.jpg`, `assets/CREDITS.md` - hero image and its source.
- `.streamlit/config.toml` - the light brand theme.
