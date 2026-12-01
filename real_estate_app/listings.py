from datetime import date, datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort
from db import run_query, run_one, run_change, run_together
from auth import current_user, login_required

listings = Blueprint("listings", __name__)

CARD_SELECT = """
    SELECT l.listing_id, l.asking_price, l.status, l.list_date,
           p.street, p.city, p.zip_code, p.bedrooms, p.bathrooms,
           p.square_feet, p.property_type,
           (SELECT ph.photo_url FROM property_photo ph
             WHERE ph.property_id = p.property_id
             ORDER BY ph.photo_url LIMIT 1)                    AS photo_url,
           EXISTS (SELECT 1 FROM listing_price_history h
                    WHERE h.listing_id = l.listing_id
                      AND h.new_price < h.old_price)           AS price_cut,
           (l.list_date >= CURRENT_DATE - 14)                  AS is_new
    FROM listing l
    JOIN property p ON p.property_id = l.property_id
"""

FEATURES = ["garage", "pool", "fireplace", "central_air"]
TYPES = ["single_family", "condo", "townhouse", "multi_family", "land"]


@listings.route("/")
def home():
    new_listings = run_query(CARD_SELECT + """
        WHERE l.status = 'active'
        ORDER BY l.list_date DESC LIMIT 6""")

    recently_sold = run_query("""
        SELECT p.street, p.city, s.sale_price, l.asking_price, s.closing_date
        FROM sale s
        JOIN offer o    ON o.offer_id = s.offer_id
        JOIN listing l  ON l.listing_id = o.listing_id
        JOIN property p ON p.property_id = l.property_id
        ORDER BY s.closing_date DESC LIMIT 4""")

    offices = run_query("""
        SELECT o.office_name, o.city, COUNT(a.agent_id) AS agent_count
        FROM office o LEFT JOIN agent a ON a.office_id = o.office_id
        GROUP BY o.office_id, o.office_name, o.city ORDER BY o.office_name""")

    stats = run_one("""
        SELECT (SELECT COUNT(*) FROM listing WHERE status = 'active')                AS for_sale,
               (SELECT ROUND(AVG(asking_price)) FROM listing WHERE status = 'active') AS avg_price,
               (SELECT COUNT(*) FROM sale)                                            AS sold,
               (SELECT COUNT(*) FROM agent)                                           AS agents""")

    towns = run_query("""
        SELECT p.city, COUNT(*) AS homes
        FROM listing l JOIN property p ON p.property_id = l.property_id
        WHERE l.status = 'active'
        GROUP BY p.city ORDER BY homes DESC, p.city""")

    agents = run_query("""
        SELECT a.first_name, a.last_name, a.preferred_language, o.office_name,
               SUM(CASE WHEN l.status = 'active' THEN 1 ELSE 0 END) AS listings
        FROM agent a
        JOIN office o ON o.office_id = a.office_id
        LEFT JOIN listing l ON l.listing_agent_id = a.agent_id
        GROUP BY a.agent_id, a.first_name, a.last_name, a.preferred_language, o.office_name
        ORDER BY CASE WHEN LOWER(a.preferred_language) = LOWER(%s) THEN 0 ELSE 1 END, listings DESC, a.last_name
        LIMIT 4""", ((current_user() or {}).get("language"),))

    return render_template("home.html", new_listings=new_listings, recently_sold=recently_sold,
                           offices=offices, stats=stats, towns=towns, agents=agents)


def search_filters(f):
    where = ["l.status = 'active'"]
    params = []

    if f.get("city"):
        where.append("LOWER(p.city) LIKE LOWER(%s)");  params.append("%" + f["city"] + "%")
    if f.get("min_price"):
        where.append("l.asking_price >= %s");  params.append(f["min_price"])
    if f.get("max_price"):
        where.append("l.asking_price <= %s");  params.append(f["max_price"])
    if f.get("bedrooms"):
        where.append("p.bedrooms >= %s");      params.append(f["bedrooms"])
    if f.get("bathrooms"):
        where.append("p.bathrooms >= %s");     params.append(f["bathrooms"])
    if f.get("type") in TYPES:
        where.append("p.property_type = %s");  params.append(f["type"])
    for feature in f.getlist("feature"):
        if feature in FEATURES:
            where.append("EXISTS (SELECT 1 FROM property_feature pf "
                         "WHERE pf.property_id = p.property_id AND pf.feature = %s)")
            params.append(feature)

    sort = {
        "newest":     "l.list_date DESC",
        "price_low":  "l.asking_price ASC",
        "price_high": "l.asking_price DESC",
        "beds":       "p.bedrooms DESC",
        "size":       "p.square_feet DESC",
    }.get(f.get("sort"), "l.list_date DESC")

    return " AND ".join(where), params, sort


@listings.route("/search")
def search():
    where, params, sort = search_filters(request.args)
    results = run_query(CARD_SELECT + " WHERE " + where + " ORDER BY " + sort, params)
    return render_template("listings/search.html", results=results, f=request.args,
                           features=FEATURES, types=TYPES)


@listings.route("/listing/<int:listing_id>")
def listing_page(listing_id):
    home = run_one("""
        SELECT l.*, p.*, a.agent_id, a.first_name AS agent_first, a.last_name AS agent_last,
               a.phone AS agent_phone, a.email AS agent_email, a.preferred_language AS agent_language,
               o.office_name,
               (CURRENT_DATE - l.list_date) AS days_on_market
        FROM listing l
        JOIN property p ON p.property_id = l.property_id
        JOIN agent a    ON a.agent_id = l.listing_agent_id
        JOIN office o   ON o.office_id = a.office_id
        WHERE l.listing_id = %s""", (listing_id,))
    if not home:
        abort(404)

    photos = run_query("SELECT photo_url FROM property_photo WHERE property_id = %s ORDER BY photo_url",
                       (home["property_id"],))
    features = run_query("SELECT feature FROM property_feature WHERE property_id = %s ORDER BY feature",
                         (home["property_id"],))
    history = run_query("""SELECT change_date, old_price, new_price FROM listing_price_history
                           WHERE listing_id = %s ORDER BY change_date""", (listing_id,))
    open_houses = run_query("""SELECT start_time, end_time FROM open_house
                               WHERE listing_id = %s AND start_time >= CURRENT_TIMESTAMP ORDER BY start_time""",
                            (listing_id,))
    estimates = run_query("""
        SELECT estimated_price, estimate_date, model_version FROM price_estimate
        WHERE property_id = %s ORDER BY estimate_date DESC LIMIT 2""", (home["property_id"],))
    estimate = estimates[0] if estimates else None
    if estimate:
        estimate["vs_asking"] = (float(home["asking_price"]) / float(estimate["estimated_price"]) - 1) * 100
        estimate["change"] = ((float(estimate["estimated_price"]) / float(estimates[1]["estimated_price"]) - 1) * 100
                              if len(estimates) > 1 else None)

    similar = run_query(CARD_SELECT + """
        WHERE l.status = 'active' AND l.listing_id <> %s
          AND p.property_type = %s
          AND p.bedrooms BETWEEN %s - 1 AND %s + 1
          AND l.asking_price BETWEEN %s * 0.75 AND %s * 1.25
        ORDER BY ABS(l.asking_price - %s) LIMIT 3""",
        (listing_id, home["property_type"], home["bedrooms"], home["bedrooms"],
         home["asking_price"], home["asking_price"], home["asking_price"]))

    if len(similar) < 3:
        found = [listing_id] + [s["listing_id"] for s in similar]
        marks = ", ".join(["%s"] * len(found))
        similar += run_query(CARD_SELECT + """
            WHERE l.status = 'active' AND p.property_type = %s
              AND l.listing_id NOT IN (""" + marks + """)
            ORDER BY ABS(l.asking_price - %s) LIMIT %s""",
            [home["property_type"]] + found + [home["asking_price"], 3 - len(similar)])

    where, params, sort = search_filters(request.args)
    browse = run_query(CARD_SELECT + " WHERE " + where + " ORDER BY " + sort + " LIMIT 60", params)

    my_offers = []
    user = current_user()
    if user and user["role"] == "client":
        my_offers = run_query("""SELECT offer_id, offer_amount, status, offer_date, counter_to_offer_id
                                 FROM offer WHERE listing_id = %s AND client_id = %s
                                 ORDER BY offer_id""", (listing_id, user["id"]))

    return render_template("listings/listing.html", home=home, photos=photos, features=features,
                           history=history, open_houses=open_houses, similar=similar, estimate=estimate,
                           my_offers=my_offers, browse=browse, today=date.today(),
                           offer_default=date.today() + timedelta(days=7))


@listings.route("/favorite/<int:listing_id>", methods=["POST"])
def toggle_favorite(listing_id):
    saved = session.get("favorites", [])
    if listing_id in saved:
        saved.remove(listing_id)
        flash("Removed from your saved homes.", "info")
    else:
        saved.append(listing_id)
        flash("Saved! Find it under My Homes.", "success")
    session["favorites"] = saved
    return redirect(request.referrer or url_for("listings.home"))


def make_sure_buyer(client_id):
    if not run_one("SELECT 1 FROM buyer WHERE client_id = %s", (client_id,)):
        run_change("INSERT INTO buyer (client_id) VALUES (%s)", (client_id,))
    return run_one("SELECT * FROM buyer WHERE client_id = %s", (client_id,))


@listings.route("/listing/<int:listing_id>/showing", methods=["POST"])
@login_required("client")
def book_showing(listing_id):
    user = current_user()
    back = url_for("listings.listing_page", listing_id=listing_id) + "#tour"

    listing = run_one("SELECT status FROM listing WHERE listing_id = %s", (listing_id,))
    try:
        when = datetime.strptime(request.form["showing_time"], "%Y-%m-%dT%H:%M")
    except (KeyError, ValueError):
        flash("Please pick a date and time.", "error")
        return redirect(back)

    if not listing or listing["status"] != "active":
        flash("Sorry, this home isn't open for showings right now.", "error")
        return redirect(back)
    if when <= datetime.now():
        flash("Please pick a time in the future.", "error")
        return redirect(back)

    buyer = make_sure_buyer(user["id"])
    hour_before, hour_after = when - timedelta(minutes=59), when + timedelta(minutes=59)

    if run_one("""SELECT 1 FROM showing WHERE listing_id = %s
                  AND showing_time BETWEEN %s AND %s""", (listing_id, hour_before, hour_after)):
        flash("That time is already booked for this home. Please choose another time.", "error")
        return redirect(back)
    if buyer["buyer_agent_id"] and run_one(
            """SELECT 1 FROM showing WHERE buyer_agent_id = %s
               AND showing_time BETWEEN %s AND %s""",
            (buyer["buyer_agent_id"], hour_before, hour_after)):
        flash("Your agent already has a showing at that time. Please choose another time.", "error")
        return redirect(back)

    run_change("""INSERT INTO showing (listing_id, client_id, buyer_agent_id, showing_time)
                  VALUES (%s, %s, %s, %s)""", (listing_id, user["id"], buyer["buyer_agent_id"], when))
    flash("Your tour is booked! See it under My Homes.", "success")
    return redirect(back)


@listings.route("/listing/<int:listing_id>/offer", methods=["POST"])
@login_required("client")
def make_offer(listing_id):
    user = current_user()
    back = url_for("listings.listing_page", listing_id=listing_id) + "#offer"
    listing = run_one("SELECT status FROM listing WHERE listing_id = %s", (listing_id,))

    try:
        amount = float(request.form["offer_amount"])
        expires = date.fromisoformat(request.form["expiration_date"])
    except (KeyError, ValueError):
        flash("Please enter an amount and an expiration date.", "error")
        return redirect(back)
    financing = request.form.get("financing_type")
    contingencies = [c for c in request.form.getlist("contingency")
                     if c in ("inspection", "financing", "appraisal")]

    if not listing or listing["status"] not in ("active", "pending"):
        flash("This home isn't taking offers.", "error")
        return redirect(back)
    if amount <= 0:
        flash("Your offer has to be more than $0.", "error")
        return redirect(back)
    if expires < date.today():
        flash("The expiration date can't be in the past.", "error")
        return redirect(back)
    if financing not in ("cash", "conventional", "fha", "va"):
        flash("Please choose how you're paying.", "error")
        return redirect(back)

    buyer = make_sure_buyer(user["id"])

    steps = [("""INSERT INTO offer (listing_id, client_id, buyer_agent_id, offer_amount,
                                    offer_date, expiration_date, financing_type, status)
                 VALUES (%s, %s, %s, %s, CURRENT_DATE, %s, %s, 'submitted')""",
              (listing_id, user["id"], buyer["buyer_agent_id"], amount, expires, financing))]
    for c in contingencies:
        steps.append(("""INSERT INTO offer_contingency (offer_id, contingency)
                         SELECT MAX(offer_id), %s FROM offer WHERE listing_id = %s AND client_id = %s""",
                      (c, listing_id, user["id"])))
    run_together(steps)

    flash("Offer sent! The listing agent will respond soon.", "success")
    return redirect(back)
