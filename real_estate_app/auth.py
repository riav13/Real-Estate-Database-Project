from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from db import run_one, run_change, run_together

auth = Blueprint("auth", __name__)


def current_user():
    return session.get("user")


def login_required(role=None):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                flash("Please log in first.", "info")
                return redirect(url_for("auth.login", next=request.path))
            if role and user["role"] != role:
                flash("That page is only for " + role + "s.", "error")
                return redirect(url_for("listings.home"))
            return view(*args, **kwargs)
        return wrapper
    return decorator


@auth.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        first = request.form["first_name"].strip()
        last = request.form["last_name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        language = request.form.get("preferred_language") or None
        is_buyer = request.form.get("is_buyer") == "yes"

        if not first or not last or "@" not in email:
            flash("Please fill in your name and a valid email.", "error")
            return render_template("auth/signup.html", form=request.form)
        if len(password) < 6:
            flash("Your password needs at least 6 characters.", "error")
            return render_template("auth/signup.html", form=request.form)
        if run_one("SELECT 1 FROM client WHERE email = %s", (email,)):
            flash("An account with that email already exists. Try logging in.", "error")
            return render_template("auth/signup.html", form=request.form)

        new = run_change(
            """INSERT INTO client (first_name, last_name, email, preferred_language, password_hash)
               VALUES (%s, %s, %s, %s, %s) RETURNING client_id""",
            (first, last, email, language, generate_password_hash(password)),
        )
        if is_buyer:
            run_change("INSERT INTO buyer (client_id) VALUES (%s)", (new["client_id"],))

        session["user"] = {"role": "client", "id": new["client_id"], "name": first, "language": language}
        flash(f"Welcome, {first}! Your client ID is #{new['client_id']}.", "success")
        return redirect(url_for("account.my_homes"))

    return render_template("auth/signup.html", form={})


@auth.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        role = request.form.get("role", "client")

        if role == "agent":
            person = run_one(
                """SELECT a.agent_id AS id, a.first_name, a.password_hash,
                          EXISTS (SELECT 1 FROM office o WHERE o.manager_agent_id = a.agent_id) AS is_manager
                   FROM agent a WHERE lower(a.email) = %s""", (email,))
        else:
            person = run_one(
                """SELECT client_id AS id, first_name, password_hash, preferred_language
                   FROM client WHERE lower(email) = %s""", (email,))

        if person and person["password_hash"] and check_password_hash(person["password_hash"], password):
            session["user"] = {
                "role": role,
                "id": person["id"],
                "name": person["first_name"],
                "is_manager": bool(person.get("is_manager")),
                "language": person.get("preferred_language"),
            }
            flash(f"Welcome back, {person['first_name']}!", "success")
            if role == "agent":
                return redirect(url_for("agent.dashboard"))
            return redirect(request.args.get("next") or url_for("account.my_homes"))

        flash("Wrong email or password.", "error")

    return render_template("auth/login.html")


@auth.route("/logout")
def logout():
    session.pop("user", None)
    flash("You're logged out. See you soon!", "info")
    return redirect(url_for("listings.home"))
