--OFFICES AND AGENTS
CREATE TABLE office (
    office_id INTEGER PRIMARY KEY,
    office_name VARCHAR(255),
    street VARCHAR(255),
    city VARCHAR(127),
    state CHAR(2),
    zip_code VARCHAR(10),
    phone VARCHAR(20),
    manager_agent_id INTEGER
);

CREATE TABLE agent (
    agent_id INTEGER PRIMARY KEY,
    first_name VARCHAR(127),
    last_name VARCHAR(127),
    phone VARCHAR(20),
    email VARCHAR(255),
    license_number VARCHAR(127),
    hire_date DATE,
    commission_rate NUMERIC(5,4), --stored as decimal
    office_id INTEGER,
    preferred_language VARCHAR(127),
    FOREIGN KEY (office_id) REFERENCES office(office_id)
);

ALTER TABLE office
    ADD FOREIGN KEY (manager_agent_id) REFERENCES agent(agent_id);

CREATE TABLE client (
    client_id INTEGER PRIMARY KEY,
    first_name VARCHAR(127),
    last_name VARCHAR(127),
    email VARCHAR(255),
    preferred_language VARCHAR(127)
);

CREATE TABLE client_phone (
    client_id INTEGER,
    phone VARCHAR(20),
    PRIMARY KEY (client_id,phone),
    FOREIGN KEY (client_id) REFERENCES client(client_id)
);

CREATE TABLE buyer (
    client_id INTEGER PRIMARY KEY,
    min_budget INTEGER,
    max_budget INTEGER,
    min_bedrooms INTEGER,
    buyer_agent_id INTEGER,
    FOREIGN KEY (client_id) REFERENCES client(client_id),
    FOREIGN KEY (buyer_agent_id) REFERENCES agent(agent_id)
);

CREATE TABLE buyer_area (
    client_id INTEGER,
    zip_code VARCHAR(10),
    PRIMARY KEY (client_id,zip_code),
    FOREIGN KEY (client_id) REFERENCES buyer(client_id)
);

--HOMES AND LISTINGS
CREATE TABLE property (
    property_id INTEGER PRIMARY KEY,
    street VARCHAR(255),
    city VARCHAR(127),
    state CHAR(2),
    zip_code VARCHAR(10),
    property_type VARCHAR(127),
    bedrooms INTEGER,
    bathrooms NUMERIC(3,1),
    square_feet INTEGER,
    lot_size_acres NUMERIC(10,2),
    year_built INTEGER
);

CREATE TABLE property_feature (
    property_id INTEGER,
    feature VARCHAR(127),
    PRIMARY KEY (property_id,feature),
    FOREIGN KEY (property_id) REFERENCES property(property_id)
);

CREATE TABLE property_photo (
    property_id INTEGER,
    photo_url TEXT,
    PRIMARY KEY (property_id,photo_url),
    FOREIGN KEY (property_id) REFERENCES property(property_id)
);

CREATE TABLE property_owner (
    property_id INTEGER,
    client_id INTEGER,
    PRIMARY KEY (property_id,client_id),
    FOREIGN KEY (property_id) REFERENCES property(property_id),
    FOREIGN KEY (client_id) REFERENCES client(client_id)
);

CREATE TABLE listing (
    listing_id INTEGER PRIMARY KEY,
    property_id INTEGER,
    listing_agent_id INTEGER,
    list_date DATE,
    expiration_date DATE,
    asking_price NUMERIC(20,2),
    status VARCHAR(20),
    FOREIGN KEY (property_id) REFERENCES property(property_id),
    FOREIGN KEY (listing_agent_id) REFERENCES agent(agent_id)
);

CREATE TABLE listing_price_history (
    listing_id INTEGER,
    change_date TIMESTAMPTZ,
    old_price NUMERIC(20,2),
    new_price NUMERIC(20,2),
    PRIMARY KEY (listing_id,change_date),
    FOREIGN KEY (listing_id) REFERENCES listing(listing_id)
);

CREATE TABLE showing (
    showing_id INTEGER PRIMARY KEY,
    listing_id INTEGER,
    client_id INTEGER,
    buyer_agent_id INTEGER,
    showing_time TIMESTAMPTZ,
    rating NUMERIC(2,1),
    feedback_comment TEXT,
    FOREIGN KEY (listing_id) REFERENCES listing(listing_id),
    FOREIGN KEY (client_id) REFERENCES buyer(client_id),
    FOREIGN KEY (buyer_agent_id) REFERENCES agent(agent_id),
    CHECK (rating BETWEEN 1 AND 5)
);

CREATE TABLE open_house (
    open_house_id INTEGER PRIMARY KEY,
    listing_id INTEGER,
    start_time TIMESTAMPTZ,
    end_time TIMESTAMPTZ,
    visitor_count INTEGER,
    FOREIGN KEY (listing_id) REFERENCES listing(listing_id)
);

--OFFERS AND SALES
CREATE TABLE offer (
    offer_id INTEGER PRIMARY KEY,
    listing_id INTEGER,
    client_id INTEGER,
    buyer_agent_id INTEGER,
    offer_amount NUMERIC(20,2),
    offer_date DATE,
    expiration_date DATE,
    financing_type VARCHAR(20),
    status VARCHAR(20),
    counter_to_offer_id INTEGER,
    FOREIGN KEY (listing_id) REFERENCES listing(listing_id),
    FOREIGN KEY (client_id) REFERENCES buyer(client_id),
    FOREIGN KEY (buyer_agent_id) REFERENCES agent(agent_id),
    FOREIGN KEY (counter_to_offer_id) REFERENCES offer(offer_id)
);
CREATE TABLE offer_contingency (
    offer_id INTEGER,
    contingency VARCHAR(20),
    PRIMARY KEY (offer_id,contingency),
    FOREIGN KEY (offer_id) REFERENCES offer(offer_id)
);

CREATE TABLE sale (
    sale_id INTEGER PRIMARY KEY,
    offer_id INTEGER,
    closing_date DATE,
    sale_price NUMERIC(20,2),
    FOREIGN KEY (offer_id) REFERENCES offer(offer_id)
);

CREATE TABLE sale_commission (
    sale_id INTEGER,
    agent_id INTEGER,
    agent_role VARCHAR(127),
    share_rate NUMERIC(5,4), --stored as decimal
    commission_amount NUMERIC(20,2),
    PRIMARY KEY (sale_id,agent_id,agent_role),
    FOREIGN KEY (sale_id) REFERENCES sale(sale_id),
    FOREIGN KEY (agent_id) REFERENCES agent(agent_id)
);

CREATE TABLE price_estimate (
    estimate_id INTEGER PRIMARY KEY,
    property_id INTEGER,
    estimate_date DATE,
    estimated_price NUMERIC(20,2),
    model_version VARCHAR(20), --assuming its supposed to vX.X?
    FOREIGN KEY (property_id) REFERENCES property(property_id)
);