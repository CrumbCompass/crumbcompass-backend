"""
Local SQLite seeder for CrumbCompass.

Creates all tables from the SQLAlchemy metadata and fills them with a small,
realistic Copenhagen demo dataset (Morning Light design world). Ratings use the
1 to 10 scale enforced by the model CheckConstraints.

Run from the backend root with the venv active:
    DATABASE_URL=sqlite:///./local.db python -m scripts.seed_local

It drops every table first, so it refuses to run against anything but SQLite
(.env points at the real Postgres database).
"""
import os
import sys

# Ensure the backend root is importable when run directly.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import Base, engine, SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    User,
    Category,
    Subcategory,
    Bakery,
    Product,
    BakeryReview,
    ProductReview,
)


def reset_schema():
    """Drop and recreate every table for a clean, repeatable seed."""
    if engine.url.get_backend_name() != "sqlite":
        sys.exit(
            f"Refusing to seed: DATABASE_URL uses '{engine.url.get_backend_name()}', not sqlite. "
            "This script drops every table. Run it as "
            "DATABASE_URL=sqlite:///./local.db python -m scripts.seed_local"
        )
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def seed():
    reset_schema()
    db = SessionLocal()
    try:
        # ----------------------------------------------------------------
        # Users (inserted directly, bypassing Supabase auth)
        # ----------------------------------------------------------------
        users = {
            "maja": User(username="maja_l", email="maja.l@example.dk", password="REDACTED-password", profile_picture=2),
            "thomas": User(username="thomas_r", email="thomas.r@example.dk", password="REDACTED-password", profile_picture=4),
            "sofie": User(username="sofie_k", email="sofie.k@example.dk", password="REDACTED-password", profile_picture=6),
            "anders": User(username="anders_b", email="anders.b@example.dk", password="REDACTED-password", profile_picture=3),
        }
        db.add_all(users.values())
        db.flush()

        # ----------------------------------------------------------------
        # Categories and subcategories
        # ----------------------------------------------------------------
        cat_pastries = Category(name="Pastries")
        cat_bread = Category(name="Bread")
        cat_cookies = Category(name="Cookies")
        db.add_all([cat_pastries, cat_bread, cat_cookies])
        db.flush()

        sub = {
            "cardamom": Subcategory(name="Cardamom bun", category_id=cat_pastries.id),
            "kanelsnegl": Subcategory(name="Kanelsnegl", category_id=cat_pastries.id),
            "tebirkes": Subcategory(name="Tebirkes", category_id=cat_pastries.id),
            "spandauer": Subcategory(name="Spandauer", category_id=cat_pastries.id),
            "croissant": Subcategory(name="Croissant", category_id=cat_pastries.id),
            "cruffin": Subcategory(name="Cruffin", category_id=cat_pastries.id),
            "sourdough": Subcategory(name="Sourdough", category_id=cat_bread.id),
            "rye": Subcategory(name="Rye", category_id=cat_bread.id),
            "chocchunk": Subcategory(name="Chocolate chunk", category_id=cat_cookies.id),
        }
        db.add_all(sub.values())
        db.flush()

        # ----------------------------------------------------------------
        # Bakeries
        # ----------------------------------------------------------------
        bakeries = {
            "juno": Bakery(
                name="Juno the Bakery",
                zip_code="2100",
                street_name="Aarhusgade",
                street_number="48",
                website_url="https://www.instagram.com/junothebakery",
            ),
            "hart": Bakery(
                name="Hart Bageri",
                zip_code="1850",
                street_name="Gammel Kongevej",
                street_number="109",
                website_url="https://hartbageri.com",
            ),
            "andersen": Bakery(
                name="Andersen & Maillard",
                zip_code="2200",
                street_name="Noerrebrogade",
                street_number="62",
                website_url="https://andersenmaillard.dk",
            ),
            "lille": Bakery(
                name="Lille Bakery",
                zip_code="1432",
                street_name="Refshalevej",
                street_number="213A",
                website_url="https://lillebakery.com",
            ),
            "sktpeders": Bakery(
                name="Skt. Peders Bageri",
                zip_code="1453",
                street_name="Sankt Peders Straede",
                street_number="29",
                website_url="https://sanktpedersbageri.dk",
            ),
            "democratic": Bakery(
                name="Democratic Coffee",
                zip_code="1172",
                street_name="Krystalgade",
                street_number="15",
                website_url="https://democraticcoffee.dk",
            ),
        }
        db.add_all(bakeries.values())
        db.flush()

        # ----------------------------------------------------------------
        # Products
        # ----------------------------------------------------------------
        products = {
            "juno_cardamom": Product(name="Cardamom Bun", bakery_id=bakeries["juno"].id,
                                     category_id=cat_pastries.id, subcategory_id=sub["cardamom"].id),
            "juno_kanel": Product(name="Kanelsnegl", bakery_id=bakeries["juno"].id,
                                  category_id=cat_pastries.id, subcategory_id=sub["kanelsnegl"].id),
            "hart_sourdough": Product(name="Country Sourdough", bakery_id=bakeries["hart"].id,
                                      category_id=cat_bread.id, subcategory_id=sub["sourdough"].id),
            "hart_croissant": Product(name="Butter Croissant", bakery_id=bakeries["hart"].id,
                                      category_id=cat_pastries.id, subcategory_id=sub["croissant"].id),
            "hart_rye": Product(name="Rye Bread", bakery_id=bakeries["hart"].id,
                                category_id=cat_bread.id, subcategory_id=sub["rye"].id),
            "andersen_cruffin": Product(name="Cruffin", bakery_id=bakeries["andersen"].id,
                                        category_id=cat_pastries.id, subcategory_id=sub["cruffin"].id),
            "andersen_cardamom": Product(name="Cardamom Bun", bakery_id=bakeries["andersen"].id,
                                         category_id=cat_pastries.id, subcategory_id=sub["cardamom"].id),
            "lille_kanel": Product(name="Kanelsnegl", bakery_id=bakeries["lille"].id,
                                   category_id=cat_pastries.id, subcategory_id=sub["kanelsnegl"].id),
            "lille_sourdough": Product(name="Sourdough Loaf", bakery_id=bakeries["lille"].id,
                                       category_id=cat_bread.id, subcategory_id=sub["sourdough"].id),
            "sktpeders_tebirkes": Product(name="Tebirkes", bakery_id=bakeries["sktpeders"].id,
                                          category_id=cat_pastries.id, subcategory_id=sub["tebirkes"].id),
            "sktpeders_spandauer": Product(name="Spandauer", bakery_id=bakeries["sktpeders"].id,
                                           category_id=cat_pastries.id, subcategory_id=sub["spandauer"].id),
            "democratic_cookie": Product(name="Chocolate Chunk Cookie", bakery_id=bakeries["democratic"].id,
                                         category_id=cat_cookies.id, subcategory_id=sub["chocchunk"].id),
        }
        db.add_all(products.values())
        db.flush()

        # ----------------------------------------------------------------
        # Bakery reviews (overall + service/price/atmosphere/location, 1 to 10)
        # ----------------------------------------------------------------
        uid = {k: v.id for k, v in users.items()}

        def br(bkey, overall, service, price, atmosphere, location, ukey, text):
            return BakeryReview(
                review=text,
                overall_rating=overall,
                service_rating=service,
                price_rating=price,
                atmosphere_rating=atmosphere,
                location_rating=location,
                user_id=uid[ukey],
                bakery_id=bakeries[bkey].id,
            )

        bakery_reviews = [
            # Juno the Bakery: overall avg 9.6
            br("juno", 10, 9, 8, 10, 9, "maja", "The cardamom bun alone is worth the trip to Oesterbro. Warm, buttery, unreal."),
            br("juno", 9, 9, 8, 9, 9, "thomas", "Small counter, tiny queue in the morning, but the pastries never miss."),
            br("juno", 10, 10, 8, 10, 9, "sofie", "My favourite bakery in the city. Everything is baked with real care."),
            br("juno", 10, 9, 9, 10, 10, "anders", "Golden light through the window and the smell of cardamom. Perfect start."),
            br("juno", 9, 9, 8, 10, 9, "maja", "Consistently excellent. The kanelsnegl is a close second to the bun."),

            # Hart Bageri: overall avg 9.0
            br("hart", 9, 9, 8, 9, 9, "thomas", "Richard Hart knows sourdough. The crust sings when you break it."),
            br("hart", 9, 8, 8, 9, 8, "sofie", "Beautiful room on Gammel Kongevej and a croissant with proper layers."),
            br("hart", 9, 9, 7, 9, 9, "anders", "Bread here has become my Saturday ritual. Deeply flavoured rye too."),

            # Andersen & Maillard: overall avg 9.0
            br("andersen", 9, 8, 7, 9, 9, "maja", "The cruffin is a small act of joy. Coffee roasting on site is a bonus."),
            br("andersen", 9, 9, 8, 9, 9, "sofie", "Noerrebro charm, friendly staff, and pastries that photograph themselves."),

            # Lille Bakery: overall avg 8.5
            br("lille", 9, 8, 8, 9, 7, "thomas", "Worth the walk out to Refshaleoen. Airy space and honest baking."),
            br("lille", 8, 8, 7, 9, 7, "anders", "A calm harbour spot. The kanelsnegl is generous and not too sweet."),

            # Skt. Peders Bageri: overall avg 8.5
            br("sktpeders", 9, 8, 9, 8, 9, "sofie", "The oldest bakery in Copenhagen and the Wednesday tebirkes prove why."),
            br("sktpeders", 8, 8, 9, 7, 9, "maja", "Old-world charm in the Latin Quarter. Spandauer done the classic way."),

            # Democratic Coffee: overall avg 8.0
            br("democratic", 8, 8, 8, 8, 9, "thomas", "Next to the library, famous for the cookie, and it earns the hype."),
            br("democratic", 8, 7, 8, 8, 8, "anders", "Great cookie, great flat white, exactly what a coffee stop should be."),
        ]
        db.add_all(bakery_reviews)

        # ----------------------------------------------------------------
        # Product reviews (overall + taste/price/presentation, 1 to 10)
        # ----------------------------------------------------------------
        def pr(pkey, overall, taste, price, presentation, ukey, text):
            return ProductReview(
                review=text,
                overall_rating=overall,
                taste_rating=taste,
                price_rating=price,
                presentation_rating=presentation,
                user_id=uid[ukey],
                product_id=products[pkey].id,
            )

        product_reviews = [
            pr("juno_cardamom", 10, 10, 8, 10, "maja", "The best cardamom bun in Copenhagen, no contest."),
            pr("juno_cardamom", 10, 10, 8, 9, "sofie", "Crisp caramelised edges, soft centre. I dream about these."),
            pr("juno_cardamom", 9, 10, 8, 9, "anders", "Worth queueing for. Ask for one straight from the oven."),
            pr("juno_kanel", 9, 9, 8, 9, "thomas", "A tight, buttery cinnamon swirl. Pairs perfectly with black coffee."),
            pr("hart_sourdough", 9, 9, 8, 9, "thomas", "Blistered crust, open crumb, gentle tang. Textbook loaf."),
            pr("hart_sourdough", 9, 9, 7, 8, "sofie", "Keeps beautifully for days. Toasted with butter it is a meal."),
            pr("hart_croissant", 9, 9, 8, 10, "maja", "Shatters into a hundred flakes. Proper laminated joy."),
            pr("hart_rye", 8, 8, 8, 8, "anders", "Dense, dark, deeply seeded. The rye you want for smoerrebroed."),
            pr("andersen_cruffin", 9, 9, 7, 10, "sofie", "Flaky, filled, and finished with sugar. A little indulgent masterpiece."),
            pr("andersen_cardamom", 8, 9, 7, 8, "maja", "A strong cardamom bun in its own right, rich and fragrant."),
            pr("lille_kanel", 8, 8, 8, 8, "thomas", "Generous swirl, not too sweet, lovely with a harbour view."),
            pr("lille_sourdough", 8, 8, 8, 8, "anders", "Rustic and satisfying. Great with the bakery cheese plate."),
            pr("sktpeders_tebirkes", 9, 9, 9, 8, "sofie", "Wednesday tebirkes are a Copenhagen institution for a reason."),
            pr("sktpeders_spandauer", 8, 8, 9, 8, "maja", "Custard centre, flaky pastry, made the same way for generations."),
            pr("democratic_cookie", 8, 9, 8, 8, "thomas", "Big, gooey, and salty-sweet. The archetypal library cookie."),
        ]
        db.add_all(product_reviews)

        db.commit()

        print("Seed complete.")
        print(f"  users:            {db.query(User).count()}")
        print(f"  categories:       {db.query(Category).count()}")
        print(f"  subcategories:    {db.query(Subcategory).count()}")
        print(f"  bakeries:         {db.query(Bakery).count()}")
        print(f"  products:         {db.query(Product).count()}")
        print(f"  bakery reviews:   {db.query(BakeryReview).count()}")
        print(f"  product reviews:  {db.query(ProductReview).count()}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
