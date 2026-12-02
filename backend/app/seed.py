"""Demo data for explicitly selected development or test environments.

Run with ENV=development or ENV=test and provide DEMO_OWNER_EMAIL and
DEMO_OWNER_PASSWORD through the process environment. This command never creates a
platform administrator and never prints account credentials.
"""
import os
import sys
from datetime import datetime, timedelta, timezone

from .db import system_tx, tenant_tx
from .kb.indexer import index_document, upsert_profile_document
from .security import hash_password

PROPERTIES = [
    ("P-1001", "Lakeview Residency", "Velachery", "Chennai", "sale", 4800000, 2, 980, ["Lift", "Covered parking", "24x7 security", "Power backup"],
     "East-facing 2 BHK on the 3rd floor, 5 minutes from Velachery MRTS and Phoenix Mall."),
    ("P-1002", "Green Meadows", "Medavakkam", "Chennai", "sale", 4250000, 2, 910, ["Children's play area", "Lift", "CCTV"],
     "Ready-to-move 2 BHK in a gated community close to schools on Medavakkam Main Road."),
    ("P-1003", "Marina Heights", "Adyar", "Chennai", "sale", 13500000, 3, 1650, ["Gym", "Swimming pool", "Clubhouse", "Covered parking"],
     "Premium 3 BHK with balcony views, walking distance to Adyar signal."),
    ("P-1004", "Sunrise Enclave", "Tambaram", "Chennai", "sale", 3600000, 2, 850, ["Lift", "Rainwater harvesting"],
     "Affordable 2 BHK near Tambaram railway station, CMDA approved."),
    ("P-1005", "Temple View Apartments", "Mylapore", "Chennai", "sale", 9800000, 3, 1320, ["Lift", "Covered parking", "Power backup"],
     "Spacious 3 BHK in the heart of Mylapore."),
    ("P-1006", "OMR Tech Park Homes", "Sholinganallur", "Chennai", "sale", 5600000, 2, 1050, ["Gym", "Swimming pool", "24x7 security"],
     "2 BHK on OMR, ideal for IT professionals, 10 minutes to ELCOT SEZ."),
    ("P-1007", "Anna Nagar Grand", "Anna Nagar", "Chennai", "sale", 21000000, 4, 2400, ["Private terrace", "Gym", "Clubhouse", "2 covered parkings"],
     "Luxury 4 BHK near Anna Nagar Tower Park."),
    ("P-1008", "Porur Lake Homes", "Porur", "Chennai", "rent", 22000, 2, 950, ["Lift", "Covered parking"],
     "Semi-furnished 2 BHK for rent near Porur junction. Family preferred."),
    ("P-1009", "Velachery Studio Nest", "Velachery", "Chennai", "rent", 14000, 1, 520, ["Lift", "Wi-Fi ready"],
     "Compact 1 BHK for rent, suitable for working professionals."),
    ("P-1010", "RS Puram Residency", "RS Puram", "Coimbatore", "sale", 6500000, 3, 1400, ["Lift", "Covered parking", "Garden"],
     "3 BHK in a quiet residential lane of RS Puram."),
    ("P-1011", "Pallavaram Classic", "Pallavaram", "Chennai", "sale", 4500000, 2, 900, ["Lift"],
     "2 BHK near the airport. (Sold — kept to demonstrate that unavailable listings are never offered.)"),
]
FAQS = [
    ("Do you help with home loans?", "Yes. We assist with home loans through SBI, HDFC and LIC Housing. Our team helps with documentation at no extra charge."),
    ("What is the booking amount?", "The booking advance is 10% of the property price. It is fully refundable within 7 days of booking."),
    ("Are your properties RERA approved?", "All our new-construction projects are TN RERA registered. Registration numbers are shared during the site visit."),
    ("What documents are needed to buy a flat?", "PAN card, Aadhaar card, the last 6 months' bank statements and the last 3 months' salary slips or 2 years' ITR for self-employed buyers."),
    ("Is there any brokerage fee?", "For sale properties we charge buyers no brokerage. For rentals the fee is one month's rent."),
]


def seed_properties(tenant_id: str) -> None:
    with tenant_tx(tenant_id) as tx:
        for code, name, loc, city, lt, price, bhk, sqft, amen, desc in PROPERTIES:
            n = code[2:]
            tx.q("insert into properties (tenant_id, code, name, location, city, listing_type, price, bhk, sqft, amenities, description, available, "
                 "images, contact_name, contact_phone) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict (tenant_id, code) do nothing",
                 [tenant_id, code, name, loc, city, lt, price, bhk, sqft, amen, desc, code != "P-1011",
                  [f"https://picsum.photos/seed/tnai-{n}-{i}/800/600" for i in (1, 2)] if code != "P-1004" else [],
                  "Karthik (Sales)", "+91 90000 12345"])


def seed_faqs(tenant_id: str) -> None:
    ids = []
    with tenant_tx(tenant_id) as tx:
        for q, a in FAQS:
            if not tx.one("select 1 from kb_documents where kind = 'faq' and question = %s", [q]):
                ids.append(tx.one("insert into kb_documents (tenant_id, kind, title, question, answer) values (%s,'faq',%s,%s,%s) returning id",
                                  [tenant_id, f"FAQ: {q}", q, a])["id"])
    for i in ids:
        index_document(tenant_id, str(i))


def create_user(email: str, password: str, name: str) -> str:
    _require_safe_demo_environment()
    with system_tx() as tx:
        return str(tx.one("insert into users (email, password_hash, full_name) values (%s,%s,%s) "
                          "on conflict (email) do update set full_name = excluded.full_name returning id",
                          [email, hash_password(password), name])["id"])


def create_tenant(owner_id: str, name: str, slug: str, active: bool = True, plan: str = "professional") -> str:
    with system_tx() as tx:
        t = tx.one("select id from tenants where slug = %s", [slug])
        if t:
            return str(t["id"])
        t = tx.one("insert into tenants (name, slug, industry, status, plan_id, onboarding_step, trial_ends_at, profile) "
                   "values (%s,%s,'real_estate',%s,%s,%s,%s,%s) returning id",
                   [name, slug, "active" if active else "onboarding", plan, 8 if active else 1, datetime.now(timezone.utc) + timedelta(days=14),
                    {"address": "No. 12, 100 Feet Road, Velachery, Chennai 600042", "city": "Chennai", "phone": "+91 90000 12345",
                     "email": "hello@example.com", "description": "Residential sales and rentals across Chennai since 2012."}])
        tx.q("insert into memberships (tenant_id, user_id, role) values (%s,%s,'owner')", [t["id"], owner_id])
        tx.q("insert into agent_configs (tenant_id, business_description, greeting) values (%s,%s,%s)",
             [t["id"], "Residential property sales and rentals in Chennai and Coimbatore.",
              "Vanakkam! 🙏 Naan Priya, Chennai Homes Realty assistant. Property thedal, site visit booking — edhu venumnaalum kelunga. "
              "You can chat in Tamil, Tanglish or English."])
    return str(t["id"])


def _require_safe_demo_environment() -> None:
    """Require an explicit safe process environment; settings defaults do not count."""
    environment = os.environ.get("ENV")
    if environment not in {"development", "test"}:
        raise RuntimeError("Demo seeding requires ENV to be explicitly set to development or test.")


def _demo_credentials() -> tuple[str, str]:
    _require_safe_demo_environment()
    email = os.environ.get("DEMO_OWNER_EMAIL", "").strip().lower()
    password = os.environ.get("DEMO_OWNER_PASSWORD", "")
    if not email or not password:
        raise RuntimeError("Demo seeding requires DEMO_OWNER_EMAIL and DEMO_OWNER_PASSWORD in the process environment.")
    if len(password.encode("utf-8")) < 12 or len(password.encode("utf-8")) > 72:
        raise RuntimeError("Demo owner password must be between 12 and 72 UTF-8 bytes.")
    return email, password


def seed_demo() -> str:
    email, password = _demo_credentials()
    owner = create_user(email, password, "Demo Owner")
    tid = create_tenant(owner, "Chennai Homes Realty", "chennai-homes-realty")
    seed_properties(tid)
    seed_faqs(tid)
    upsert_profile_document(tid)
    return tid


def main() -> None:
    tid = seed_demo()
    print(f"Demo business seeded (tenant {tid}). Credentials were not printed.")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc
