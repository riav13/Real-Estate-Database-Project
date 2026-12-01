import os
from flask import Flask, render_template, session, flash, redirect, request, url_for
from dotenv import load_dotenv

from listings import listings
from auth import auth, current_user
from account import account
from agent import agent

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-me-to-any-long-random-text")
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

app.register_blueprint(listings)
app.register_blueprint(auth)
app.register_blueprint(account)
app.register_blueprint(agent)


def speaks_my_language(agent_language):
    user = current_user()
    mine = (user or {}).get("language")
    return bool(user and user["role"] == "client" and mine and agent_language
                and mine.lower() != "english" and mine.lower() == agent_language.lower())


@app.context_processor
def add_globals():
    return {"user": current_user(), "favorites": session.get("favorites", []),
            "speaks_my_language": speaks_my_language}


@app.template_filter("money")
def money(value):
    return "${:,.0f}".format(value or 0)


@app.template_filter("nice_type")
def nice_type(value):
    return (value or "").replace("_", " ").title()


@app.errorhandler(413)
def too_big(error):
    flash("Those photos are too big together (25 MB max). Try fewer or smaller photos.", "error")
    return redirect(request.referrer or url_for("listings.home"))


@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=True)
