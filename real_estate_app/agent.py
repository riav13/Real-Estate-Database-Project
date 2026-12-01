import os
import uuid
from datetime import date, datetime, time
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, current_app
from db import run_query, run_one, run_change, run_together
from auth import current_user, login_required
from listings import FEATURES, TYPES

agent = Blueprint("agent", __name__, url_prefix="/agent")

PHOTO_TYPES = {"jpg", "jpeg", "png", "webp"}


def check_photos(files):
    for file in files:
        if file and file.filename:
            ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
            if ext not in PHOTO_TYPES:
                return f"'{file.filename}' isn't a photo. Please use JPG, PNG or WEBP files."
    return None


def save_photos(files):
    folder = os.path.join(current_app.root_path, "static", "images", "uploads")
    os.makedirs(folder, exist_ok=True)
    urls = []
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    for number, file in enumerate([f for f in files if f and f.filename], start=1):
        ext = file.filename.rsplit(".", 1)[-1].lower()
        name = f"{stamp}-{number:02d}-{uuid.uuid4().hex[:6]}.{ext}"
        file.save(os.path.join(folder, name))
        urls.append(f"/static/images/uploads/{name}")
    return urls


@agent.route("/")
@login_required("agent")
def dashboard():
    aid = current_user()["id"]

    my_listings = run_query("""
        SELECT l.listing_id, l.asking_price, l.status, l.list_date, p.street, p.city,
               (CURRENT_DATE - l.list_date) AS days_on_market,
               (SELECT COUNT(*) FROM offer o WHERE o.listing_id = l.listing_id) AS offers,
               (SELECT COUNT(*) FROM showing s WHERE s.listing_id = l.listing_id) AS showings,
               (SELECT COUNT(*) FROM property_photo ph WHERE ph.property_id = l.property_id) AS photos
        FROM listing l JOIN property p ON p.property_id = l.property_id
        WHERE l.listing_agent_id = %s
        ORDER BY (l.status = 'active') DESC, l.list_date DESC""", (aid,))

    offers = run_query("""
        SELECT o.offer_id, o.offer_amount, o.status, o.offer_date, o.expiration_date,
               o.financing_type, o.counter_to_offer_id, l.listing_id, l.asking_price, l.status AS listing_status,
               p.street, c.first_name || ' ' || c.last_name AS buyer_name,
               EXISTS (SELECT 1 FROM sale s WHERE s.offer_id = o.offer_id) AS has_sale
        FROM offer o
        JOIN listing l  ON l.listing_id = o.listing_id
        JOIN property p ON p.property_id = l.property_id
        JOIN client c   ON c.client_id = o.client_id
        WHERE l.listing_agent_id = %s
        ORDER BY o.offer_id DESC""", (aid,))

    conditions = run_query("""
        SELECT oc.offer_id, oc.contingency
        FROM offer_contingency oc
        JOIN offer o   ON o.offer_id = oc.offer_id
        JOIN listing l ON l.listing_id = o.listing_id
        WHERE l.listing_agent_id = %s
        ORDER BY oc.contingency""", (aid,))
    for o in offers:
        o["contingencies"] = ", ".join(c["contingency"] for c in conditions if c["offer_id"] == o["offer_id"])

    showings = run_query("""
        SELECT s.showing_time, p.street, p.city, c.first_name || ' ' || c.last_name AS buyer_name,
               l.listing_id, (l.listing_agent_id = %(a)s) AS my_listing
        FROM showing s
        JOIN listing l  ON l.listing_id = s.listing_id
        JOIN property p ON p.property_id = l.property_id
        JOIN client c   ON c.client_id = s.client_id
        WHERE s.showing_time >= CURRENT_TIMESTAMP AND (l.listing_agent_id = %(a)s OR s.buyer_agent_id = %(a)s)
        ORDER BY s.showing_time""", {"a": aid})

    open_houses = run_query("""
        SELECT oh.open_house_id, oh.start_time, oh.end_time, oh.visitor_count, p.street, l.listing_id,
               (oh.start_time > CURRENT_TIMESTAMP) AS upcoming
        FROM open_house oh
        JOIN listing l  ON l.listing_id = oh.listing_id
        JOIN property p ON p.property_id = l.property_id
        WHERE l.listing_agent_id = %s
        ORDER BY oh.start_time DESC""", (aid,))

    earnings = run_one("""
        SELECT COUNT(DISTINCT sc.sale_id) AS sales, COALESCE(SUM(sc.commission_amount), 0) AS commission
        FROM sale_commission sc JOIN sale s ON s.sale_id = sc.sale_id
        WHERE sc.agent_id = %s AND EXTRACT(YEAR FROM s.closing_date) = EXTRACT(YEAR FROM CURRENT_DATE)""", (aid,))

    return render_template("agent/dashboard.html", my_listings=my_listings, offers=offers,
                           showings=showings, earnings=earnings, open_houses=open_houses,
                           today=date.today())


@agent.route("/listing/new", methods=["GET", "POST"])
@login_required("agent")
def new_listing():
    if request.method == "POST":
        f = request.form
        try:
            price = float(f["asking_price"])
        except ValueError:
            price = 0
        if price <= 0:
            flash("The asking price must be more than $0.", "error")
            return render_template("agent/listing_form.html", f=f, features=FEATURES, types=TYPES)

        photos = request.files.getlist("photos")
        problem = check_photos(photos)
        if problem:
            flash(problem, "error")
            return render_template("agent/listing_form.html", f=f, features=FEATURES, types=TYPES)

        owner = None
        if f.get("owner_email"):
            owner = run_one("SELECT client_id FROM client WHERE lower(email) = lower(%s)", (f["owner_email"],))
            if not owner:
                flash("No client has that email. Ask the seller to sign up first.", "error")
                return render_template("agent/listing_form.html", f=f, features=FEATURES, types=TYPES)

        prop = run_change("""
            INSERT INTO property (street, city, state, zip_code, property_type, bedrooms, bathrooms,
                                  square_feet, lot_size_acres, year_built)
            VALUES (%s, %s, 'CT', %s, %s, %s, %s, %s, %s, %s) RETURNING property_id""",
            (f["street"], f["city"], f["zip_code"], f["property_type"], f.get("bedrooms") or None,
             f.get("bathrooms") or None, f.get("square_feet") or None, f.get("lot_size_acres") or None,
             f.get("year_built") or None))
        pid = prop["property_id"]

        steps = [("INSERT INTO property_feature VALUES (%s, %s)", (pid, feat))
                 for feat in f.getlist("feature") if feat in FEATURES]
        for url in save_photos(photos):
            steps.append(("INSERT INTO property_photo VALUES (%s, %s)", (pid, url)))
        if owner:
            steps.append(("INSERT INTO property_owner VALUES (%s, %s)", (pid, owner["client_id"])))
        steps.append(("""INSERT INTO listing (property_id, listing_agent_id, list_date, expiration_date,
                                              asking_price, status)
                         VALUES (%s, %s, CURRENT_DATE, CURRENT_DATE + 180, %s, 'active')""",
                      (pid, current_user()["id"], price)))
        if f.get("square_feet"):
            steps.append(("""INSERT INTO price_estimate (property_id, estimate_date, estimated_price, model_version)
                             SELECT %s, CURRENT_DATE, ROUND(AVG(l.asking_price / p.square_feet) * %s, -3),
                                    'price-per-sqft'
                             FROM listing l JOIN property p ON p.property_id = l.property_id
                             WHERE p.property_type = %s AND p.square_feet > 0 AND p.property_id <> %s
                             HAVING COUNT(*) > 0""",
                          (pid, int(f["square_feet"]), f["property_type"], pid)))
        run_together(steps)
        flash("Your new listing is live!", "success")
        return redirect(url_for("agent.dashboard"))

    return render_template("agent/listing_form.html", f={}, features=FEATURES, types=TYPES)


@agent.route("/listing/<int:listing_id>/photos", methods=["POST"])
@login_required("agent")
def add_photos(listing_id):
    listing = run_one("SELECT property_id FROM listing WHERE listing_id = %s AND listing_agent_id = %s",
                      (listing_id, current_user()["id"]))
    if not listing:
        abort(404)
    photos = [p for p in request.files.getlist("photos") if p and p.filename]
    problem = check_photos(photos)
    if not photos:
        flash("Please choose at least one photo.", "error")
    elif problem:
        flash(problem, "error")
    else:
        run_together([("INSERT INTO property_photo VALUES (%s, %s)", (listing["property_id"], url))
                      for url in save_photos(photos)])
        flash(f"{len(photos)} photo{'s' if len(photos) != 1 else ''} added.", "success")
    return redirect(url_for("agent.dashboard"))


@agent.route("/listing/<int:listing_id>/update", methods=["POST"])
@login_required("agent")
def update_listing(listing_id):
    listing = run_one("SELECT * FROM listing WHERE listing_id = %s AND listing_agent_id = %s",
                      (listing_id, current_user()["id"]))
    if not listing:
        abort(404)

    try:
        new_price = float(request.form["asking_price"])
    except ValueError:
        new_price = 0
    new_status = request.form.get("status")

    if new_price <= 0:
        flash("The price must be more than $0.", "error")
        return redirect(url_for("agent.dashboard"))
    if new_status not in ("active", "withdrawn", "expired") and new_status != listing["status"]:
        flash("Pending and sold are set automatically by offers and sales.", "error")
        return redirect(url_for("agent.dashboard"))

    steps = []
    if new_price != float(listing["asking_price"]):
        if run_one("""SELECT 1 FROM listing_price_history
                      WHERE listing_id = %s AND change_date = CURRENT_DATE""", (listing_id,)):
            steps.append(("""UPDATE listing_price_history SET new_price = %s
                             WHERE listing_id = %s AND change_date = CURRENT_DATE""", (new_price, listing_id)))
        else:
            steps.append(("""INSERT INTO listing_price_history (listing_id, change_date, old_price, new_price)
                             VALUES (%s, CURRENT_DATE, %s, %s)""", (listing_id, listing["asking_price"], new_price)))
    steps.append(("UPDATE listing SET asking_price = %s, status = %s WHERE listing_id = %s",
                  (new_price, new_status or listing["status"], listing_id)))
    run_together(steps)
    flash("Listing updated.", "success")
    return redirect(url_for("agent.dashboard"))


def my_open_house(open_house_id):
    return run_one("""SELECT oh.*, (oh.start_time <= CURRENT_TIMESTAMP) AS started FROM open_house oh
                      JOIN listing l ON l.listing_id = oh.listing_id
                      WHERE oh.open_house_id = %s AND l.listing_agent_id = %s""",
                   (open_house_id, current_user()["id"]))


@agent.route("/open-house/new", methods=["POST"])
@login_required("agent")
def schedule_open_house():
    back = url_for("agent.dashboard") + "#open-houses"
    f = request.form
    try:
        listing_id = int(f["listing_id"])
        day = date.fromisoformat(f["day"])
        start = datetime.combine(day, time.fromisoformat(f["start"]))
        end = datetime.combine(day, time.fromisoformat(f["end"]))
    except (KeyError, ValueError):
        flash("Please pick a home, a date, a start time and an end time.", "error")
        return redirect(back)

    listing = run_one("SELECT status FROM listing WHERE listing_id = %s AND listing_agent_id = %s",
                      (listing_id, current_user()["id"]))
    if not listing or listing["status"] != "active":
        flash("Open houses can only be held for your active listings.", "error")
    elif start <= datetime.now():
        flash("Please pick a time in the future.", "error")
    elif end <= start:
        flash("The end time must be after the start time.", "error")
    elif run_one("""SELECT 1 FROM open_house WHERE listing_id = %s
                    AND start_time < %s AND end_time > %s""", (listing_id, end, start)):
        flash("This home already has an open house during that time.", "error")
    elif run_one("""SELECT 1 FROM showing WHERE listing_id = %s
                    AND showing_time >= %s AND showing_time < %s""", (listing_id, start, end)):
        flash("A buyer has a tour booked during that time. Please pick another time.", "error")
    else:
        run_change("INSERT INTO open_house (listing_id, start_time, end_time) VALUES (%s, %s, %s)",
                   (listing_id, start, end))
        flash("Open house scheduled. Buyers can see it on the listing page.", "success")
    return redirect(back)


@agent.route("/open-house/<int:open_house_id>/visitors", methods=["POST"])
@login_required("agent")
def open_house_visitors(open_house_id):
    back = url_for("agent.dashboard") + "#open-houses"
    oh = my_open_house(open_house_id)
    if not oh:
        abort(404)
    try:
        visitors = int(request.form["visitor_count"])
    except (KeyError, ValueError):
        visitors = -1
    if not oh["started"]:
        flash("You can enter the visitor count once the open house has started.", "error")
    elif visitors < 0:
        flash("Please enter the number of visitors (0 or more).", "error")
    else:
        run_change("UPDATE open_house SET visitor_count = %s WHERE open_house_id = %s",
                   (visitors, open_house_id))
        flash("Visitor count saved.", "success")
    return redirect(back)


@agent.route("/open-house/<int:open_house_id>/cancel", methods=["POST"])
@login_required("agent")
def cancel_open_house(open_house_id):
    back = url_for("agent.dashboard") + "#open-houses"
    oh = my_open_house(open_house_id)
    if not oh:
        abort(404)
    if oh["started"]:
        flash("Past open houses can't be cancelled.", "error")
    else:
        run_change("DELETE FROM open_house WHERE open_house_id = %s", (open_house_id,))
        flash("Open house cancelled.", "info")
    return redirect(back)


@agent.route("/offer/<int:offer_id>/<action>", methods=["POST"])
@login_required("agent")
def offer_action(offer_id, action):
    offer = run_one("""SELECT o.*, l.listing_agent_id FROM offer o
                       JOIN listing l ON l.listing_id = o.listing_id WHERE o.offer_id = %s""", (offer_id,))
    if not offer or offer["listing_agent_id"] != current_user()["id"]:
        abort(404)
    if offer["status"] != "submitted":
        flash("Only open offers can be changed.", "error")
        return redirect(url_for("agent.dashboard") + "#offers")
    if offer["counter_to_offer_id"]:
        flash("This is your own counteroffer. The buyer has to answer it.", "info")
        return redirect(url_for("agent.dashboard") + "#offers")

    if action == "accept":
        if run_one("SELECT 1 FROM offer WHERE listing_id = %s AND status = 'accepted'", (offer["listing_id"],)):
            flash("This listing already has an accepted offer.", "error")
            return redirect(url_for("agent.dashboard") + "#offers")
        run_together([
            ("UPDATE offer SET status = 'accepted' WHERE offer_id = %s", (offer_id,)),
            ("UPDATE listing SET status = 'pending' WHERE listing_id = %s", (offer["listing_id"],)),
        ])
        flash("Offer accepted. The listing is now pending.", "success")

    elif action == "reject":
        run_change("UPDATE offer SET status = 'rejected' WHERE offer_id = %s", (offer_id,))
        flash("Offer rejected.", "info")

    elif action == "counter":
        try:
            amount = float(request.form["counter_amount"])
        except (KeyError, ValueError):
            amount = 0
        if amount <= 0:
            flash("Please enter a counter amount.", "error")
            return redirect(url_for("agent.dashboard") + "#offers")
        run_together([
            ("UPDATE offer SET status = 'countered' WHERE offer_id = %s", (offer_id,)),
            ("""INSERT INTO offer (listing_id, client_id, buyer_agent_id, offer_amount, offer_date,
                                   expiration_date, financing_type, status, counter_to_offer_id)
                VALUES (%s, %s, %s, %s, CURRENT_DATE, CURRENT_DATE + 5, %s, 'submitted', %s)""",
             (offer["listing_id"], offer["client_id"], offer["buyer_agent_id"], amount,
              offer["financing_type"], offer_id)),
        ])
        flash("Counteroffer sent to the buyer.", "success")

    return redirect(url_for("agent.dashboard") + "#offers")


@agent.route("/offer/<int:offer_id>/sale", methods=["GET", "POST"])
@login_required("agent")
def record_sale(offer_id):
    offer = run_one("""
        SELECT o.*, l.listing_agent_id, l.asking_price, p.street, p.city,
               c.first_name || ' ' || c.last_name AS buyer_name
        FROM offer o JOIN listing l ON l.listing_id = o.listing_id
        JOIN property p ON p.property_id = l.property_id
        JOIN client c ON c.client_id = o.client_id
        WHERE o.offer_id = %s""", (offer_id,))
    if not offer or offer["listing_agent_id"] != current_user()["id"]:
        abort(404)

    if request.method == "POST":
        f = request.form
        try:
            price = float(f["sale_price"])
            total_pct = float(f["total_commission"])
            listing_share = float(f["listing_share"])
            buyer_share = float(f["buyer_share"])
            closing = date.fromisoformat(f["closing_date"])
        except (KeyError, ValueError):
            flash("Please fill in every field.", "error")
            return redirect(request.url)

        if offer["status"] != "accepted":
            flash("A sale can only be recorded for an accepted offer.", "error")
        elif run_one("SELECT 1 FROM sale WHERE offer_id = %s", (offer_id,)):
            flash("This offer already has a sale.", "error")
        elif price <= 0:
            flash("The sale price must be more than $0.", "error")
        elif abs(listing_share + buyer_share - 100) > 0.001:
            flash("The two commission shares must add up to 100%.", "error")
        elif closing < offer["offer_date"]:
            flash("The closing date can't be before the offer date.", "error")
        else:
            total = price * total_pct / 100
            buyer_agent = offer["buyer_agent_id"] or offer["listing_agent_id"]
            run_together([
                ("INSERT INTO sale (offer_id, closing_date, sale_price) VALUES (%s, %s, %s)",
                 (offer_id, closing, price)),
                ("""INSERT INTO sale_commission (sale_id, agent_id, agent_role, share_rate, commission_amount)
                    SELECT sale_id, %s, 'listing', %s, %s FROM sale WHERE offer_id = %s""",
                 (offer["listing_agent_id"], listing_share / 100, round(total * listing_share / 100, 2), offer_id)),
                ("""INSERT INTO sale_commission (sale_id, agent_id, agent_role, share_rate, commission_amount)
                    SELECT sale_id, %s, 'buyer', %s, %s FROM sale WHERE offer_id = %s""",
                 (buyer_agent, buyer_share / 100, round(total * buyer_share / 100, 2), offer_id)),
                ("UPDATE listing SET status = 'sold' WHERE listing_id = %s", (offer["listing_id"],)),
            ])
            flash("Sale recorded! The listing is now marked sold. 🔑", "success")
            return redirect(url_for("agent.dashboard"))
        return redirect(request.url)

    return render_template("agent/record_sale.html", offer=offer, today=date.today())


@agent.route("/manager")
@login_required("agent")
def manager():
    me = current_user()
    office = run_one("SELECT * FROM office WHERE manager_agent_id = %s", (me["id"],))
    if not office:
        flash("Only office managers can see that page.", "error")
        return redirect(url_for("agent.dashboard"))
    oid = office["office_id"]

    monthly = run_query("""
        SELECT EXTRACT(YEAR FROM s.closing_date) AS yr, EXTRACT(MONTH FROM s.closing_date) AS mon,
               COUNT(*) AS sales, SUM(s.sale_price) AS total
        FROM sale s
        JOIN offer o   ON o.offer_id = s.offer_id
        JOIN listing l ON l.listing_id = o.listing_id
        JOIN agent a   ON a.agent_id = l.listing_agent_id
        WHERE a.office_id = %s
        GROUP BY EXTRACT(YEAR FROM s.closing_date), EXTRACT(MONTH FROM s.closing_date)
        ORDER BY yr DESC, mon DESC""", (oid,))

    commissions = run_query("""
        SELECT EXTRACT(YEAR FROM s.closing_date) AS yr, EXTRACT(MONTH FROM s.closing_date) AS mon,
               SUM(sc.commission_amount) AS commission
        FROM sale s
        JOIN sale_commission sc ON sc.sale_id = s.sale_id
        JOIN offer o   ON o.offer_id = s.offer_id
        JOIN listing l ON l.listing_id = o.listing_id
        JOIN agent a   ON a.agent_id = l.listing_agent_id
        WHERE a.office_id = %s
        GROUP BY EXTRACT(YEAR FROM s.closing_date), EXTRACT(MONTH FROM s.closing_date)""", (oid,))

    for m in monthly:
        m["month"] = date(int(m["yr"]), int(m["mon"]), 1).strftime("%b %Y")
        m["commission"] = sum(c["commission"] for c in commissions
                              if c["yr"] == m["yr"] and c["mon"] == m["mon"])

    agents = run_query("""
        SELECT a.first_name, a.last_name,
               COUNT(DISTINCT sc.sale_id) AS sales,
               COALESCE(SUM(sc.commission_amount), 0) AS commission,
               (SELECT COUNT(*) FROM listing l WHERE l.listing_agent_id = a.agent_id AND l.status = 'active') AS active
        FROM agent a LEFT JOIN sale_commission sc ON sc.agent_id = a.agent_id
        WHERE a.office_id = %s
        GROUP BY a.agent_id, a.first_name, a.last_name
        ORDER BY commission DESC, a.last_name""", (oid,))

    stale = run_query("""
        SELECT l.listing_id, p.street, p.city, l.asking_price, (CURRENT_DATE - l.list_date) AS days,
               a.first_name || ' ' || a.last_name AS agent_name
        FROM listing l JOIN property p ON p.property_id = l.property_id
        JOIN agent a ON a.agent_id = l.listing_agent_id
        WHERE l.status = 'active' AND l.list_date < CURRENT_DATE - 90
          AND NOT EXISTS (SELECT 1 FROM offer o WHERE o.listing_id = l.listing_id)
        ORDER BY days DESC""")

    return render_template("agent/manager.html", office=office, monthly=monthly, agents=agents, stale=stale)
