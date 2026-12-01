from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from db import run_query, run_one, run_change, run_together
from auth import current_user, login_required
from listings import CARD_SELECT

account = Blueprint("account", __name__)


@account.route("/my-homes")
@login_required("client")
def my_homes():
    cid = current_user()["id"]
    buyer = run_one("SELECT * FROM buyer WHERE client_id = %s", (cid,))

    saved_ids = session.get("favorites", [])
    saved = []
    if saved_ids:
        marks = ", ".join(["%s"] * len(saved_ids))
        saved = run_query(CARD_SELECT + " WHERE l.listing_id IN (" + marks + ")", saved_ids)

    matches = []
    if buyer:
        where = ["l.status = 'active'"]
        params = []
        if buyer["min_budget"]:
            where.append("l.asking_price >= %s")
            params.append(buyer["min_budget"])
        if buyer["max_budget"]:
            where.append("l.asking_price <= %s")
            params.append(buyer["max_budget"])
        if buyer["min_bedrooms"]:
            where.append("p.bedrooms >= %s")
            params.append(buyer["min_bedrooms"])
        if run_one("SELECT 1 FROM buyer_area WHERE client_id = %s", (cid,)):
            where.append("p.zip_code IN (SELECT zip_code FROM buyer_area WHERE client_id = %s)")
            params.append(cid)
        matches = run_query(CARD_SELECT + " WHERE " + " AND ".join(where) +
                            " ORDER BY l.list_date DESC LIMIT 6", params)

    showings = run_query("""
        SELECT s.showing_id, s.showing_time, s.rating, s.feedback_comment,
               l.listing_id, p.street, p.city, (s.showing_time > CURRENT_TIMESTAMP) AS upcoming
        FROM showing s
        JOIN listing l  ON l.listing_id = s.listing_id
        JOIN property p ON p.property_id = l.property_id
        WHERE s.client_id = %s ORDER BY s.showing_time DESC""", (cid,))

    offers = run_query("""
        SELECT o.offer_id, o.offer_amount, o.status, o.offer_date, o.expiration_date,
               o.counter_to_offer_id, l.listing_id, l.asking_price, p.street, p.city
        FROM offer o
        JOIN listing l  ON l.listing_id = o.listing_id
        JOIN property p ON p.property_id = l.property_id
        WHERE o.client_id = %s ORDER BY o.offer_id DESC""", (cid,))

    purchases = run_query("""
        SELECT p.street, p.city, s.sale_price, s.closing_date
        FROM sale s JOIN offer o ON o.offer_id = s.offer_id
        JOIN listing l ON l.listing_id = o.listing_id
        JOIN property p ON p.property_id = l.property_id
        WHERE o.client_id = %s ORDER BY s.closing_date DESC""", (cid,))

    selling = run_query("""
        SELECT l.listing_id, l.asking_price, l.status, l.list_date, p.street, p.city,
               (SELECT COUNT(*) FROM offer o WHERE o.listing_id = l.listing_id) AS offer_count,
               (SELECT COUNT(*) FROM showing s WHERE s.listing_id = l.listing_id) AS showing_count,
               (SELECT MAX(o.offer_amount) FROM offer o WHERE o.listing_id = l.listing_id) AS best_offer
        FROM property_owner po
        JOIN property p ON p.property_id = po.property_id
        JOIN listing l  ON l.property_id = p.property_id
        WHERE po.client_id = %s ORDER BY l.list_date DESC""", (cid,))

    return render_template("account/my_homes.html", buyer=buyer, saved=saved, matches=matches,
                           showings=showings, offers=offers, purchases=purchases, selling=selling)


@account.route("/offer/<int:offer_id>/respond", methods=["POST"])
@login_required("client")
def respond_counter(offer_id):
    cid = current_user()["id"]
    choice = request.form.get("choice")
    offer = run_one("""SELECT o.*, l.status AS listing_status FROM offer o
                       JOIN listing l ON l.listing_id = o.listing_id
                       WHERE o.offer_id = %s AND o.client_id = %s""", (offer_id, cid))

    if not offer or not offer["counter_to_offer_id"] or offer["status"] != "submitted":
        flash("That counteroffer can't be answered.", "error")
        return redirect(url_for("account.my_homes") + "#offers")

    if choice == "accept":
        if run_one("SELECT 1 FROM offer WHERE listing_id = %s AND status = 'accepted'",
                   (offer["listing_id"],)):
            flash("This home already has an accepted offer.", "error")
            return redirect(url_for("account.my_homes") + "#offers")
        run_together([
            ("UPDATE offer SET status = 'accepted' WHERE offer_id = %s", (offer_id,)),
            ("UPDATE listing SET status = 'pending' WHERE listing_id = %s", (offer["listing_id"],)),
        ])
        flash("You accepted the counteroffer! The home is now pending. 🎉", "success")
    else:
        run_change("UPDATE offer SET status = 'rejected' WHERE offer_id = %s", (offer_id,))
        flash("You declined the counteroffer.", "info")
    return redirect(url_for("account.my_homes") + "#offers")


@account.route("/showing/<int:showing_id>/feedback", methods=["POST"])
@login_required("client")
def showing_feedback(showing_id):
    rating = request.form.get("rating", type=int)
    if not rating or not 1 <= rating <= 5:
        flash("Please pick a rating from 1 to 5.", "error")
    else:
        run_change("""UPDATE showing SET rating = %s, feedback_comment = %s
                      WHERE showing_id = %s AND client_id = %s AND showing_time < CURRENT_TIMESTAMP""",
                   (rating, request.form.get("comment") or None, showing_id, current_user()["id"]))
        flash("Thanks for your feedback!", "success")
    return redirect(url_for("account.my_homes") + "#tours")


@account.route("/account", methods=["GET", "POST"])
@login_required("client")
def settings():
    cid = current_user()["id"]

    if request.method == "POST":
        f = request.form
        min_b = f.get("min_budget") or None
        max_b = f.get("max_budget") or None
        if min_b and max_b and float(min_b) > float(max_b):
            flash("Your minimum budget can't be more than your maximum.", "error")
            return redirect(url_for("account.settings"))

        phones = [p.strip() for p in f.get("phones", "").split(",") if p.strip()]
        zips = [z.strip() for z in f.get("zip_codes", "").split(",") if z.strip()]
        steps = [
            ("""UPDATE client SET first_name = %s, last_name = %s, preferred_language = %s
                WHERE client_id = %s""",
             (f["first_name"], f["last_name"], f.get("preferred_language") or None, cid)),
            ("DELETE FROM client_phone WHERE client_id = %s", (cid,)),
        ] + [("INSERT INTO client_phone VALUES (%s, %s)", (cid, p)) for p in phones]

        if f.get("is_buyer") == "yes":
            buyer_values = (min_b, max_b, f.get("min_bedrooms") or None, f.get("buyer_agent_id") or None, cid)
            if run_one("SELECT 1 FROM buyer WHERE client_id = %s", (cid,)):
                steps.append(("""UPDATE buyer SET min_budget = %s, max_budget = %s, min_bedrooms = %s,
                                 buyer_agent_id = %s WHERE client_id = %s""", buyer_values))
            else:
                steps.append(("""INSERT INTO buyer (min_budget, max_budget, min_bedrooms, buyer_agent_id, client_id)
                                 VALUES (%s, %s, %s, %s, %s)""", buyer_values))
            steps += [("DELETE FROM buyer_area WHERE client_id = %s", (cid,))] + \
                     [("INSERT INTO buyer_area VALUES (%s, %s)", (cid, z)) for z in zips]

        run_together(steps)
        session["user"]["name"] = f["first_name"]
        session["user"]["language"] = f.get("preferred_language") or None
        session.modified = True
        flash("Your account is updated.", "success")
        return redirect(url_for("account.settings"))

    me = run_one("SELECT * FROM client WHERE client_id = %s", (cid,))
    phones = run_query("SELECT phone FROM client_phone WHERE client_id = %s", (cid,))
    buyer = run_one("SELECT * FROM buyer WHERE client_id = %s", (cid,))
    zips = run_query("SELECT zip_code FROM buyer_area WHERE client_id = %s", (cid,))
    agents = run_query("""SELECT agent_id, first_name, last_name, preferred_language
                          FROM agent
                          ORDER BY CASE WHEN LOWER(preferred_language) = LOWER(%s) THEN 0 ELSE 1 END,
                                   first_name""",
                       (me["preferred_language"],))
    return render_template("account/settings.html", me=me, buyer=buyer, agents=agents,
                           phones=", ".join(p["phone"] for p in phones),
                           zips=", ".join(z["zip_code"] for z in zips))


@account.route("/account/delete", methods=["POST"])
@login_required("client")
def delete_account():
    cid = current_user()["id"]
    if run_one("SELECT 1 FROM sale s JOIN offer o ON o.offer_id = s.offer_id WHERE o.client_id = %s", (cid,)):
        flash("This account has a completed purchase on record, so it can't be deleted.", "error")
        return redirect(url_for("account.settings"))
    run_together([
        ("""DELETE FROM offer_contingency WHERE offer_id IN
              (SELECT offer_id FROM offer WHERE client_id = %s)""", (cid,)),
        ("DELETE FROM offer WHERE client_id = %s AND counter_to_offer_id IS NOT NULL", (cid,)),
        ("DELETE FROM offer WHERE client_id = %s", (cid,)),
        ("DELETE FROM showing WHERE client_id = %s", (cid,)),
        ("DELETE FROM buyer_area WHERE client_id = %s", (cid,)),
        ("DELETE FROM buyer WHERE client_id = %s", (cid,)),
        ("DELETE FROM client_phone WHERE client_id = %s", (cid,)),
        ("DELETE FROM property_owner WHERE client_id = %s", (cid,)),
        ("DELETE FROM client WHERE client_id = %s", (cid,)),
    ])
    session.clear()
    flash("Your account was deleted.", "info")
    return redirect(url_for("listings.home"))
