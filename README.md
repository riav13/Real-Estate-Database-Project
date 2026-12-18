# CT Homes: Real Estate Database Project [CSE 4701]

![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?logo=flask&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![psycopg](https://img.shields.io/badge/psycopg-3-blue)
![Bootstrap](https://img.shields.io/badge/Bootstrap-5.3-7952B3?logo=bootstrap&logoColor=white)

CT Homes is a full-stack real estate web app for Connecticut, built for our CSE 4701: Principles of Databases course. It works like a mini Zillow, where buyers search and make offers, agents manage listings and sales, and managers track monthly reports.

## Features
- **Home page:** hero with search, stats from the database, featured listings with photos, towns, agents, recent sales, offices
- **Search:** filter by city, price, beds, baths, type and features; sort by newest, price, beds, size
- **Listing page:** whole photos with a full-screen viewer (‹ › to flip through), CT Homes price estimate, key facts, features, price history, open houses, mortgage calculator, agent card, similar homes (same type, ±1 bedroom, price within 25%)
- **Accounts:** sign up (one client ID for every agent and office), log in and out for clients and agents
- **Saved homes:** tap the heart on any home
- **Buyers:** book tours, make offers with conditions, answer counteroffers, rate tours, "Homes for you" matches
- **Sellers:** see their listings, tours, offers and best offer
- **Agents:** dashboard, new listings with photo upload (add more photos later), automatic price estimate from similar homes, price and status changes (saved to price history), schedule and cancel open houses and record visitor counts, accept, reject or counter offers, record a sale with the commission split
- **Language matching:** agents who speak the buyer's language get a "✓ Speaks your language" badge and are listed first
- **Managers:** monthly sales chart, top agents, homes with no offers after 90 days
- **Rule checks** with friendly messages: no double-booked tours, no offers on sold homes, one accepted offer per home, commission shares must add up to 100%, and more

## Screenshots
| Home | Listing |
| --- | --- |
| ![Home page](docs/screenshots/home.png) | ![Listing page](docs/screenshots/listing.png) |
| **Agent dashboard** | **Manager reports** |
| ![Agent dashboard](docs/screenshots/agent.png) | ![Manager page](docs/screenshots/manager.png) |

## How to run it (Mac)
You need a PostgreSQL database. Pick one:
- **Online (Neon, free, no install):** on neon.tech make a project, open **SQL Editor**, paste all of `real_estate_app/sql/practice_schema.sql`, click **Run**. Then click **Connect** to see your host, database, user and password.
- **On your laptop:** in pgAdmin, right-click the `real_estate` database → Query Tool → open `real_estate_app/sql/practice_schema.sql` → ▶ Execute.

Then, from the real_estate_app folder (`cd real_estate_app`):
1. Make a virtual environment:
   ```
   python3 -m venv venv
   source venv/bin/activate
   ```
2. Install the packages: `pip install -r requirements.txt`
3. Copy `.env.example`, name the copy `.env`, and fill in your database details.
   For Neon, also set `DB_SSLMODE=require`.
4. Start the app: `python3 app.py`, then open **http://127.0.0.1:5000**

**Demo accounts** (password `password123`; select "I'm an agent" for agents):
buyer `arjun@example.com` · seller `nina@example.com` · agent `leo@hearthkey.com` · manager `maya@hearthkey.com`

## Project structure
```
Real-Estate-Database-Project/
├── README.md
├── deliverables/
│   ├── ER_diagram.pdf          # ER diagram with all relationships
│   ├── schema.sql              # Deliverable 2: tables, constraints, views, indexes
│   └── schema.txt              # Same schema as plain text
└── real_estate_app/            # Flask web app
    ├── app.py                  # Starts the app and connects the 4 page files
    ├── listings.py             # Home, search, listing page, saving homes, booking tours, making offers
    ├── auth.py                 # Sign up, log in, log out
    ├── account.py              # My Homes and account settings (clients)
    ├── agent.py                # Agent dashboard, listings, offers, sales, manager page
    ├── db.py                   # Talks to the database: `run_query`, `run_one`, `run_change`, `run_together`
    ├── requirements.txt        # Python packages
    ├── .env.example            # Copy to .env and add database details
    ├── sql/
    │   └── practice_schema.sql # Tables + sample data used in the app
    ├── templates/              # The HTML pages. `base.html` is the shared menu; `_macros.html` has the home card
    └── static/                 # CSS and home photos
        ├── style.css           # All colors and styles (colors are at the top)
        └── images/             # Photos (free from unsplash.com)
```

## The SQL scripts
There are two SQL files with the same tables, keys and relationships:

| File | Used for |
| --- | --- |
| `real_estate_app/sql/practice_schema.sql` | **Running the app.** Builds the tables and loads sample data. Run it again any time to reset. |
| `deliverables/schema.sql` | **Deliverable 2.** Our ER diagram translated into a relational schema, with constraints, views and indexes. |

The only differences are minor column sizes (e.g. NUMERIC(15,2) vs NUMERIC(12,2)) and extra views/indexes in `schema.sql`.

What the app expects:
- The table and column names from our Tables doc
- `password_hash VARCHAR(255)` on **client** and **agent** for logins
- IDs that number themselves: `INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY`
- Sample rows in **price_estimate**, so listing pages show an estimate (see the end of `practice_schema.sql`)

What `schema.sql` adds for Deliverable 2:
- Views: `office_monthly_sales`, `active_listings`, `agent_earnings`
- Indexes on frequently searched columns: `offer(listing_id)`, `listing(listing_agent_id)`, `listing(status)`, `property(city)`

Photos agents upload are saved in `real_estate_app/static/images/uploads/` (kept off GitHub, so each laptop has its own).

## Contributors
[![Ria V.](https://img.shields.io/badge/Ria-181717?logo=github&logoColor=white)](https://github.com/riav13)
[![Riddhi S.](https://img.shields.io/badge/Riddhi-181717?logo=github&logoColor=white)](https://github.com/r-sharma2)
[![Rahee P.](https://img.shields.io/badge/Rahee-181717?logo=github&logoColor=white)](https://github.com/Rahee1106)
[![Ananya S.](https://img.shields.io/badge/Ananya-181717?logo=github&logoColor=white)](https://github.com/ananyasol)