"""FoodBridge - a demo board for surplus-food donations.

Data is stored in the local SQLite database (final.db). The welfare organizations
are a hard-coded demo list and there is no automated or "intelligent" matching:
a person reads an available donation and picks an organization by hand.

The Donate food tab has an optional "AI Food Assistant" that reads a message
(English or Roman Urdu) and extracts form fields with Gemini. It needs a
GEMINI_API_KEY in .env (optional GEMINI_MODEL). Without a working key the manual
form keeps working unchanged.

Hero photo: Unsplash (free license) - see assets/CREDITS.md.
"""

import base64
import json
import os
import random
import sqlite3
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

AREAS = ["North Nazimabad", "Gulshan", "Korangi", "Saddar", "Clifton"]
CATEGORIES = ["Cooked meals", "Bakery", "Dry ration", "Other"]
STORAGE = ["Room temperature", "Refrigerated", "Frozen", "Kept hot"]
ORGS = {"Demo Welfare A": ("North Nazimabad", 50),
        "Demo Welfare B": ("Gulshan", 30),
        "Demo Welfare C": ("Korangi", 100)}
STEPS = ["Available", "Accepted", "Pickup Assigned", "Collected", "Delivered"]
HERO_IMAGE = os.path.join("assets", "food-donation.jpg")

st.set_page_config(page_title="FoodBridge",
                   page_icon=":material/volunteer_activism:", layout="wide")


# --------------------------------------------------------------------------- #
# Data layer (unchanged workflow)
# --------------------------------------------------------------------------- #
def run(sql, args=()):
    con = sqlite3.connect("final.db")
    con.row_factory = sqlite3.Row
    with con:
        rows = [dict(r) for r in con.execute(sql, args).fetchall()]
    con.close()
    return rows


def now():
    return datetime.now().isoformat(timespec="minutes")


def log(donation_id, status):
    run("INSERT INTO history VALUES (?, ?, ?)", (donation_id, status, now()))


def move(donation_id, status):
    run("UPDATE donations SET status=? WHERE id=?", (status, donation_id))
    log(donation_id, status)
    st.rerun()


run("""CREATE TABLE IF NOT EXISTS donations (id INTEGER PRIMARY KEY, donor TEXT,
    category TEXT, quantity INTEGER, area TEXT, deadline TEXT, storage TEXT,
    allergens TEXT, status TEXT, org TEXT, volunteer TEXT, code TEXT)""")
run("CREATE TABLE IF NOT EXISTS history (donation_id INTEGER, status TEXT, at TEXT)")
run("""CREATE TABLE IF NOT EXISTS requests (id INTEGER PRIMARY KEY, org TEXT,
    area TEXT, meals INTEGER, needed_on TEXT, notes TEXT)""")


# --------------------------------------------------------------------------- #
# Presentation helpers
# --------------------------------------------------------------------------- #
def hero_html():
    """Hero banner. Uses the local photo when present, otherwise a CSS gradient."""
    background = "linear-gradient(120deg, #123B2D 0%, #138A5B 100%)"
    if os.path.exists(HERO_IMAGE):
        with open(HERO_IMAGE, "rb") as image_file:
            encoded = base64.b64encode(image_file.read()).decode()
        background = ("linear-gradient(95deg, rgba(18,59,45,0.95) 0%, "
                      "rgba(18,59,45,0.80) 45%, rgba(19,138,91,0.30) 100%), "
                      f"url('data:image/jpeg;base64,{encoded}')")
    return f"""
    <style>
      .fb-hero {{
        border-radius: 18px; overflow: hidden; background-size: cover;
        background-position: center 40%; background-image: {background};
        padding: 2.6rem 2.2rem; min-height: 250px; display: flex;
        flex-direction: column; justify-content: center;
        box-shadow: 0 10px 30px rgba(18, 59, 45, 0.18);
      }}
      .fb-hero-badge {{
        width: fit-content; background: #F4A340; color: #123B2D; font-weight: 700;
        font-size: 0.72rem; letter-spacing: 0.09em; text-transform: uppercase;
        padding: 0.3rem 0.7rem; border-radius: 999px; margin-bottom: 0.9rem;
      }}
      .fb-hero h1 {{
        color: #FFFFFF; font-size: 2.15rem; line-height: 1.15;
        font-weight: 700; margin: 0 0 0.6rem 0;
      }}
      .fb-hero p {{ color: #E7F1EB; font-size: 1.02rem; max-width: 54ch; margin: 0; }}
    </style>
    <div class="fb-hero">
      <span class="fb-hero-badge">Demo project</span>
      <h1>Turning surplus food into community support</h1>
      <p>A demonstration board where restaurants and bakeries post surplus food,
         local welfare organizations accept it, and volunteers handle pickup
         and delivery end to end.</p>
    </div>
    """


def counts_df(rows, field, order=None):
    """Count of donations per value of ``field``, as a small tidy dataframe."""
    frame = pd.DataFrame(rows)
    if frame.empty or field not in frame:
        return pd.DataFrame({field: [], "donations": []})
    counts = frame[field].value_counts()
    if order is not None:
        counts = counts.reindex(order).fillna(0)
    out = counts.rename_axis(field).reset_index(name="donations")
    out["donations"] = out["donations"].astype(int)
    return out


def bar_spec(frame, field):
    return {
        "grid": {"left": 8, "right": 12, "top": 24, "bottom": 8, "containLabel": True},
        "tooltip": {"trigger": "axis"},
        "xAxis": {"type": "category", "axisLabel": {"interval": 0}},
        "yAxis": {"type": "value", "minInterval": 1},
        "dataset": {"source": frame},
        "series": [{"type": "bar", "encode": {"x": field, "y": "donations"}}],
    }


def pie_spec(frame, field):
    return {
        "tooltip": {"trigger": "item"},
        "legend": {"bottom": 0},
        "dataset": {"source": frame},
        "series": [{"type": "pie", "radius": ["42%", "68%"],
                    "center": ["50%", "44%"],
                    "encode": {"itemName": field, "value": "donations"}}],
    }


# --------------------------------------------------------------------------- #
# AI Food Assistant (Gemini). Optional: the manual form works without it.
# The assistant only extracts details from a message. It is never asked - and
# never allowed - to say whether food is safe to eat.
# --------------------------------------------------------------------------- #
AI_SYSTEM = (
    "You extract structured data from a food-donation description written in English "
    "or Roman Urdu. Reply with JSON only and no extra commentary. You must never give "
    "advice and never state whether the food is safe, fresh or fit to eat; you are not "
    "allowed to judge food safety."
)


def load_env_file(path=".env"):
    """Load KEY=VALUE pairs from a .env file into os.environ (existing values win)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def ai_extract(message):
    """Ask Gemini for the five donation fields. Returns (data, model). Raises on failure."""
    load_env_file()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("no GEMINI_API_KEY found in .env")
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError("the google-genai package is not installed") from exc

    prompt = (
        "Extract the food donation details from the text below and return JSON with "
        "exactly these keys: category, quantity, area, deadline, allergens.\n"
        f"- category: one of {CATEGORIES}, otherwise \"Other\".\n"
        "- quantity: integer number of meals or boxes; use 1 if unknown.\n"
        f"- area: one of {AREAS} if mentioned, otherwise an empty string.\n"
        "- deadline: ISO-8601 local datetime (YYYY-MM-DDTHH:MM) if a pickup time is "
        "mentioned, otherwise an empty string.\n"
        "- allergens: any allergens mentioned, otherwise an empty string.\n"
        f"Never comment on food safety.\n\nText: {message}"
    )

    models = [os.environ.get("GEMINI_MODEL", "").strip() or "gemini-flash-latest",
              "gemini-2.5-flash"]
    client = genai.Client(api_key=api_key)
    last_error = None
    for model in dict.fromkeys(models):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=AI_SYSTEM,
                    response_mime_type="application/json",
                    temperature=0,
                ),
            )
            return json.loads(response.text), model
        except Exception as exc:  # bad model name, network, quota, ...
            last_error = exc
    raise RuntimeError(str(last_error))


def apply_ai_to_form(data):
    """Write extracted values into the donation form's session state (validated)."""
    category = str(data.get("category", "")).strip()
    st.session_state["d_category"] = category if category in CATEGORIES else "Other"

    try:
        quantity = int(float(data.get("quantity") or 10))
    except (TypeError, ValueError):
        quantity = 10
    st.session_state["d_quantity"] = min(max(quantity, 1), 1000)

    area = str(data.get("area", "")).strip()
    st.session_state["d_area"] = area if area in AREAS else AREAS[0]

    when = str(data.get("deadline", "")).strip()
    if when:
        try:
            parsed = datetime.fromisoformat(when)
            st.session_state["d_day"] = parsed.date()
            st.session_state["d_time"] = parsed.time().replace(second=0, microsecond=0)
        except ValueError:
            pass

    allergens = str(data.get("allergens", "")).strip()
    if allergens:
        st.session_state["d_allergens"] = allergens


# Headings use the darker brand green; body text stays on the theme's text color.
st.html("<style>h1, h2, h3, h4 { color: #123B2D; }</style>")

st.title("FoodBridge")
st.caption("A demo project. Organizations, requests and donations are sample data.")

all_donations = run("SELECT * FROM donations")
total_meals = sum(d["quantity"] for d in all_donations)
delivered_meals = sum(d["quantity"] for d in all_donations if d["status"] == "Delivered")

home, donate, request, match, track, impact = st.tabs([
    ":material/home: Home",
    ":material/storefront: Donate food",
    ":material/volunteer_activism: Request food",
    ":material/handshake: Matching",
    ":material/local_shipping: Tracking",
    ":material/insights: Impact",
])


# --------------------------------------------------------------------------- #
# Home
# --------------------------------------------------------------------------- #
with home:
    st.html(hero_html())

    st.subheader("At a glance")
    st.caption("Live counts from the demo database.")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Donations posted", len(all_donations), border=True)
    m2.metric("Meals or boxes pledged", total_meals, border=True)
    m3.metric("Completed deliveries",
              sum(d["status"] == "Delivered" for d in all_donations), border=True)
    m4.metric("Welfare organizations", len(ORGS), border=True,
              help="Demo organizations, not real partners.")

    st.subheader("How it works")
    steps = [
        ("1. Post the surplus food", ":material/storefront:",
         "A restaurant or bakery lists what is left over, the pickup area and a "
         "deadline in the Donate food tab."),
        ("2. An organization accepts", ":material/handshake:",
         "A demo welfare organization with enough capacity takes the donation in "
         "the Matching tab."),
        ("3. A volunteer delivers", ":material/local_shipping:",
         "A volunteer collects it with the donor's pickup code and marks it "
         "delivered in the Tracking tab."),
    ]
    for col, (title, icon, text) in zip(st.columns(3), steps):
        with col.card(title, icon=icon):
            st.write(text)

    st.subheader("Organizations")
    st.caption("Sample data for the demo. These are not real partners.")
    for col, (name, (area, capacity)) in zip(st.columns(3), ORGS.items()):
        with col.card(name):
            st.badge("DEMO", color="orange")
            st.write(area)
            st.caption(f"Capacity up to {capacity} meals")

    open_requests = run("SELECT * FROM requests ORDER BY needed_on")
    if open_requests:
        st.subheader("Requests")
        for r in open_requests:
            st.caption(f"{r['org']} needs {r['meals']} meals in {r['area']} "
                       f"by {r['needed_on']}. {r['notes']}")


# --------------------------------------------------------------------------- #
# Donate food
# --------------------------------------------------------------------------- #
with donate:
    st.subheader("Post a food donation")
    st.caption("Publishing creates a 4-digit pickup code to give the volunteer.")

    defaults = {"d_donor": "", "d_category": CATEGORIES[0], "d_quantity": 10,
                "d_area": AREAS[0], "d_day": date.today(),
                "d_time": (datetime.now() + timedelta(hours=3)).time(),
                "d_storage": STORAGE[0], "d_allergens": ""}
    for field, value in defaults.items():
        st.session_state.setdefault(field, value)

    with st.container(border=True):
        st.markdown("**AI Food Assistant**")
        st.caption("Describe the surplus food in English or Roman Urdu. Gemini fills the "
                   "form below; review and edit anything. Nothing is saved until Publish.")
        st.text_area("Your message", key="ai_message", height=90,
                     placeholder="e.g. 20 boxes chicken biryani bache hain, Gulshan se "
                                 "pick up, 9 baje tak, nuts hain")
        if st.button("Extract with AI", type="primary",
                     icon=":material/auto_awesome:"):
            message = st.session_state.get("ai_message", "").strip()
            if not message:
                st.warning("Type a message first.")
            else:
                try:
                    with st.spinner("Asking Gemini..."):
                        data, model = ai_extract(message)
                except Exception as exc:
                    st.warning(f"AI extraction is unavailable ({exc}). "
                               "You can still fill the form below by hand.")
                else:
                    apply_ai_to_form(data)
                    st.success(f"Form filled from your message (model: {model}). "
                               "Review and edit, then press Publish.")
        st.caption("The assistant only extracts details; it never judges whether food is "
                   "safe to eat. Any allergen text is what the sender described and is not "
                   "a safety guarantee.")

    with st.container(border=True):
        with st.form("donation", clear_on_submit=True):
            left, right = st.columns(2)
            donor = left.text_input("Restaurant or bakery name", key="d_donor")
            category = left.selectbox("Food category", CATEGORIES, key="d_category")
            quantity = left.number_input("Meals or boxes", 1, 1000, key="d_quantity")
            area = left.selectbox("Pickup area", AREAS, key="d_area")
            day = right.date_input("Pickup deadline date", key="d_day")
            at = right.time_input("Pickup deadline time", key="d_time")
            storage = right.selectbox("Storage", STORAGE, key="d_storage")
            allergens = right.text_input("Allergens, if known", key="d_allergens")
            if st.form_submit_button("Publish donation", type="primary"):
                deadline = datetime.combine(day, at)
                if not donor.strip() or deadline <= datetime.now():
                    st.error("Enter a donor name and a deadline in the future.")
                else:
                    run("INSERT INTO donations (donor, category, quantity, area, deadline, storage, "
                        "allergens, status, code) VALUES (?,?,?,?,?,?,?,?,?)",
                        (donor.strip(), category, quantity, area, deadline.isoformat(timespec="minutes"),
                         storage, allergens or "Not provided", "Available",
                         str(random.randint(1000, 9999))))
                    new = run("SELECT * FROM donations ORDER BY id DESC LIMIT 1")[0]
                    log(new["id"], "Available")
                    st.success(f"Donation #{new['id']} published. Your pickup code is {new['code']}. "
                               "Give it to the volunteer at collection.")


# --------------------------------------------------------------------------- #
# Request food
# --------------------------------------------------------------------------- #
with request:
    st.subheader("Post a food request")
    st.caption("Organizations can ask for a number of meals in a given area.")
    with st.container(border=True):
        with st.form("request", clear_on_submit=True):
            org = st.selectbox("Organization", list(ORGS))
            meals = st.number_input("Meals needed", 1, 1000, 25)
            needed = st.date_input("Needed by", date.today())
            notes = st.text_input("Notes")
            if st.form_submit_button("Post request", type="primary"):
                run("INSERT INTO requests (org, area, meals, needed_on, notes) VALUES (?,?,?,?,?)",
                    (org, ORGS[org][0], meals, str(needed), notes))
                st.rerun()


donations = run("SELECT * FROM donations ORDER BY deadline")


# --------------------------------------------------------------------------- #
# Matching
# --------------------------------------------------------------------------- #
with match:
    open_items = [d for d in donations if d["status"] == "Available" and d["deadline"] > now()]
    if not open_items:
        st.info("No available donations. Add one in the Donate food tab.")
    for d in open_items:
        with st.card(f"Donation #{d['id']} - {d['donor']}"):
            st.write(f"{d['quantity']} {d['category']} - pickup in {d['area']}")
            st.caption(f"Storage: {d['storage']}. Allergens: {d['allergens']}.")
            hours = (datetime.fromisoformat(d["deadline"]) - datetime.now()).total_seconds() / 3600
            (st.error if hours < 2 else st.success)(f"{hours:.1f} hours left for pickup")
            safe = st.checkbox("The organization has checked food safety requirements",
                               key=f"s{d['id']}")
            fits = sorted((o for o in ORGS.items() if o[1][1] >= d["quantity"]),
                          key=lambda o: (o[1][0] != d["area"], o[1][1]))
            if not fits:
                st.warning("No organization has enough capacity.")
            for name, (area, capacity) in fits:
                reason = "same area" if area == d["area"] else area
                if st.button(f"Accept: {name} ({reason}, capacity {capacity})",
                             key=f"a{d['id']}{name}", disabled=not safe):
                    run("UPDATE donations SET org=? WHERE id=?", (name, d["id"]))
                    move(d["id"], "Accepted")


# --------------------------------------------------------------------------- #
# Tracking
# --------------------------------------------------------------------------- #
with track:
    active = [d for d in donations if d["status"] != "Available"]
    if not active:
        st.info("Accept a donation in the Matching tab to start tracking it.")
    for d in active:
        with st.card(f"Donation #{d['id']} - {d['donor']}"):
            st.write(f"Status: {d['status']} - assigned to {d['org'] or 'no organization yet'}")
            st.progress(STEPS.index(d["status"]) / 4)
            if d["status"] == "Accepted":
                who = st.text_input("Volunteer name", key=f"v{d['id']}")
                if st.button("Assign pickup", key=f"p{d['id']}") and who.strip():
                    run("UPDATE donations SET volunteer=? WHERE id=?", (who.strip(), d["id"]))
                    move(d["id"], "Pickup Assigned")
            elif d["status"] == "Pickup Assigned":
                code = st.text_input("4-digit pickup code from donor", key=f"c{d['id']}")
                if st.button("Confirm collection", key=f"k{d['id']}"):
                    if code.strip() == d["code"]:
                        move(d["id"], "Collected")
                    st.error("Wrong code.")
            elif d["status"] == "Collected":
                if st.button("Mark delivered", key=f"d{d['id']}"):
                    move(d["id"], "Delivered")
            for h in run("SELECT * FROM history WHERE donation_id=?", (d["id"],)):
                st.caption(f"{h['status']}: {h['at'].replace('T', ' ')}")


# --------------------------------------------------------------------------- #
# Impact
# --------------------------------------------------------------------------- #
with impact:
    st.subheader("Impact")
    st.caption("Every figure is computed from the donations stored in the demo database.")
    i1, i2, i3, i4 = st.columns(4)
    i1.metric("Total donations", len(donations), border=True)
    i2.metric("Pending pickups",
              sum(d["status"] in ("Accepted", "Pickup Assigned") for d in donations), border=True)
    i3.metric("Completed deliveries",
              sum(d["status"] == "Delivered" for d in donations), border=True)
    i4.metric("Meals delivered", delivered_meals, border=True)

    if not donations:
        st.info("No donations yet. Post one in the Donate food tab to see the charts.")
    else:
        st.subheader("Donations by status")
        st.echarts_chart(bar_spec(counts_df(donations, "status", STEPS), "status"),
                         height=280, alt="Number of donations in each workflow status")

        st.subheader("Donations by area and category")
        area_col, cat_col = st.columns(2)
        area_col.echarts_chart(bar_spec(counts_df(donations, "area"), "area"),
                               height=280, alt="Number of donations by pickup area")
        cat_col.echarts_chart(pie_spec(counts_df(donations, "category"), "category"),
                              height=280, alt="Share of donations by food category")
