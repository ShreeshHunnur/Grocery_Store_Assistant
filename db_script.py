import os
import sqlite3
from datetime import datetime, UTC

DB_DIR = "data"
DB_PATH = os.path.join(DB_DIR, "products.db")

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;

-- Categories
CREATE TABLE IF NOT EXISTS categories (
  category_id     INTEGER PRIMARY KEY,
  category_name   TEXT NOT NULL UNIQUE,
  parent_id       INTEGER,
  FOREIGN KEY (parent_id) REFERENCES categories(category_id)
);

-- Products
CREATE TABLE IF NOT EXISTS products (
  product_id      INTEGER PRIMARY KEY,
  sku             TEXT NOT NULL UNIQUE,             -- UNIQUE needed for ON CONFLICT(sku)
  upc             TEXT UNIQUE,                      -- optional unique
  product_name    TEXT NOT NULL,
  brand           TEXT,
  category_id     INTEGER,
  unit_size       TEXT,
  unit_type       TEXT,
  description     TEXT,
  tags            TEXT,
  price           REAL NOT NULL,
  created_at      TEXT DEFAULT (datetime('now')),
  updated_at      TEXT DEFAULT (datetime('now')),
  FOREIGN KEY (category_id) REFERENCES categories(category_id)
);

-- Shelves
CREATE TABLE IF NOT EXISTS shelves (
  shelf_id        INTEGER PRIMARY KEY,
  aisle           TEXT NOT NULL,
  bay             TEXT,
  shelf_number    INTEGER,
  notes           TEXT,
  UNIQUE (aisle, bay, shelf_number)
);

-- Product <-> Shelf mapping
CREATE TABLE IF NOT EXISTS product_locations (
  product_id      INTEGER,
  shelf_id        INTEGER,
  PRIMARY KEY (product_id, shelf_id),
  FOREIGN KEY (product_id) REFERENCES products(product_id),
  FOREIGN KEY (shelf_id) REFERENCES shelves(shelf_id)
);

-- Inventory
CREATE TABLE IF NOT EXISTS inventory (
  inventory_id    INTEGER PRIMARY KEY,
  product_id      INTEGER NOT NULL UNIQUE,          -- UNIQUE needed for ON CONFLICT(product_id)
  current_stock   INTEGER NOT NULL DEFAULT 0,
  min_stock       INTEGER NOT NULL DEFAULT 0,
  max_stock       INTEGER NOT NULL DEFAULT 0,
  reorder_point   INTEGER NOT NULL DEFAULT 0,
  last_updated    TEXT DEFAULT (datetime('now')),
  FOREIGN KEY (product_id) REFERENCES products(product_id)
);

-- Helpful indexes
CREATE INDEX IF NOT EXISTS idx_products_name ON products(product_name);
CREATE INDEX IF NOT EXISTS idx_products_sku  ON products(sku);
CREATE INDEX IF NOT EXISTS idx_products_upc  ON products(upc);
CREATE INDEX IF NOT EXISTS idx_products_cat  ON products(category_id);
CREATE INDEX IF NOT EXISTS idx_inventory_pid ON inventory(product_id);
CREATE INDEX IF NOT EXISTS idx_shelves_loc   ON shelves(aisle, bay, shelf_number);

-- Ensure UNIQUE indexes exist for upsert conflict targets (works even on pre-existing DBs)
CREATE UNIQUE INDEX IF NOT EXISTS uniq_products_sku   ON products(sku);
CREATE UNIQUE INDEX IF NOT EXISTS uniq_inventory_pid  ON inventory(product_id);
"""

CATEGORIES = [
  ("Produce", None),
  ("Dairy", None),
  ("Bakery", None),
  ("Pantry", None),
  ("Beverages", None),
  ("Snacks", None),
  ("Frozen", None),
  ("Gluten-Free", "Pantry"),
  ("Organic", "Produce"),
]

SHELVES = [
  ("Aisle 1", "Bay A", 1, "Milk bottom shelf for heavier items"),
  ("Aisle 1", "Bay A", 2, "Yogurt and cream"),
  ("Aisle 1", "Bay B", 3, "Cheese and butter"),
  ("Aisle 2", "Bay A", 2, "Breads"),
  ("Aisle 2", "Bay B", 3, "Gluten-free bread"),
  ("Aisle 3", "Bay A", 1, "Fresh produce lower"),
  ("Aisle 3", "Bay A", 2, "Fresh produce middle"),
  ("Aisle 3", "Bay B", 3, "Organic produce"),
  ("Aisle 4", "Bay A", 3, "Pasta and sauces"),
  ("Aisle 4", "Bay B", 2, "Canned goods"),
  ("Aisle 5", "Bay A", 2, "Juices"),
  ("Aisle 5", "Bay B", 3, "Sodas and sparkling"),
  ("Aisle 6", "Bay A", 2, "Snacks chips & nuts"),
  ("Aisle 7", "Bay A", 2, "Frozen veggies"),
  ("Aisle 7", "Bay B", 3, "Ice cream"),
]

PRODUCTS = [
  ("SKU-APL-ORG-001","094000012345","Organic Gala Apples","FreshFarm","Produce","1 lb","bag","Crisp organic Gala apples, great for snacking","organic,fruit",3.99,"A3-B-3"),
  ("SKU-APL-RED-002","094000012346","Red Delicious Apples","FreshFarm","Produce","1 lb","bag","Classic red apples","fruit",2.49,"A3-A-2"),
  ("SKU-BAN-001","094000012347","Bananas","Tropicana","Produce","1 kg","bunch","Ripe bananas","fruit",1.19,"A3-A-1"),
  ("SKU-MLK-WHO-001","036000291452","Whole Milk 1L","DairyPure","Dairy","1 L","bottle","Whole milk, pasteurized","dairy",2.49,"A1-A-1"),
  ("SKU-MLK-ALM-001","041196910743","Almond Milk Unsweetened 1L","Almondee","Dairy","1 L","carton","Unsweetened almond milk","dairy,vegan,gluten-free",3.99,"A1-A-1"),
  ("SKU-YGT-GRK-001","036000315789","Greek Yogurt Plain 500g","Yoguru","Dairy","500 g","tub","Thick plain Greek yogurt","dairy,high-protein",2.99,"A1-A-2"),
  ("SKU-CHS-CHED-001","041196910755","Cheddar Cheese 200g","CheezCo","Dairy","200 g","block","Mild cheddar cheese","dairy",3.49,"A1-B-3"),
  ("SKU-BRD-WHT-001","036000111111","White Bread Loaf","BakeHouse","Bakery","700 g","loaf","Soft white sandwich bread","bakery",1.99,"A2-A-2"),
  ("SKU-BRD-WHT-GF-001","036000222222","Gluten-Free White Bread","BakeHouse GF","Bakery","600 g","loaf","Soft gluten-free bread","bakery,gluten-free",3.99,"A2-B-3"),
  ("SKU-PAST-SPAG-001","036000333333","Spaghetti 500g","PastaVita","Pantry","500 g","box","Durum wheat semolina spaghetti","pantry",1.49,"A4-A-3"),
  ("SKU-PAST-GF-001","036000333334","Gluten-Free Penne 400g","PastaVita GF","Pantry","400 g","box","Corn & rice penne pasta","pantry,gluten-free",2.99,"A2-B-3"),
  ("SKU-SAUC-TOM-001","036000444444","Tomato Basil Pasta Sauce 680g","Saucy","Pantry","680 g","jar","Tomato basil sauce","pantry",3.29,"A4-A-3"),
  ("SKU-CAN-BEAN-001","036000555555","Black Beans 400g","PantryPro","Pantry","400 g","can","Canned black beans","pantry,vegan",0.99,"A4-B-2"),
  ("SKU-JCE-ORG-001","036000666666","Orange Juice 1L","CitrusCo","Beverages","1 L","carton","100% orange juice, no pulp","beverage",2.99,"A5-A-2"),
  ("SKU-SOD-CL-001","036000777777","Cola 1.5L","FizzUp","Beverages","1.5 L","bottle","Classic cola","beverage",1.49,"A5-B-3"),
  ("SKU-CHP-PT-001","036000888888","Potato Chips Salted 150g","Crunchy","Snacks","150 g","bag","Classic salted chips","snack",1.99,"A6-A-2"),
  ("SKU-NUT-ALM-001","036000999999","Roasted Almonds 200g","Nutri","Snacks","200 g","pack","Lightly salted almonds","snack,gluten-free",4.99,"A6-A-2"),
  ("SKU-FRZ-PEA-001","035000111111","Frozen Peas 500g","FreezeFresh","Frozen","500 g","bag","IQF green peas","frozen,vegan",1.49,"A7-A-2"),
  ("SKU-ICE-VAN-001","035000222222","Vanilla Ice Cream 1L","Creamy","Frozen","1 L","tub","Classic vanilla ice cream","frozen,dairy",3.99,"A7-B-3"),
  ("SKU-APL-ORG-HNY-001","094000012348","Organic Honeycrisp Apples","FreshFarm","Produce","1 lb","bag","Crisp organic Honeycrisp apples","organic,fruit",4.49,"A3-B-3"),
  ("SKU-YGT-GRK-STR-001","036000315790","Greek Yogurt Strawberry 150g","Yoguru","Dairy","150 g","cup","Strawberry flavored Greek yogurt","dairy",1.19,"A1-A-2"),
  ("SKU-PAST-WHO-001","036000333335","Whole Wheat Fusilli 500g","PastaVita","Pantry","500 g","box","Whole wheat pasta","pantry,whole-grain",1.79,"A4-A-3"),
  ("SKU-OIL-OLV-001","036000444445","Extra Virgin Olive Oil 1L","Olivio","Pantry","1 L","bottle","Cold-pressed extra virgin olive oil","pantry",8.99,"A4-B-2"),
  ("SKU-RCE-BSM-001","036000555556","Basmati Rice 1kg","RiceKing","Pantry","1 kg","bag","Long-grain basmati","pantry,gluten-free",3.49,"A4-B-2"),
  ("SKU-TMT-CHRY-001","094000012349","Cherry Tomatoes 250g","FreshFarm","Produce","250 g","box","Sweet cherry tomatoes","produce",2.29,"A3-A-2"),
  ("SKU-LTT-ICE-001","094000012350","Iceberg Lettuce","FreshFarm","Produce","1 head","piece","Crisp iceberg lettuce","produce",1.29,"A3-A-1"),
  ("SKU-BRD-SD-001","036000111112","Sourdough Bread Loaf","BakeHouse","Bakery","700 g","loaf","Crusty sourdough","bakery",2.99,"A2-A-2"),
  ("SKU-MLK-SKM-001","036000291453","Skim Milk 1L","DairyPure","Dairy","1 L","bottle","0% fat milk","dairy",2.39,"A1-A-1"),
  ("SKU-CHS-MOZ-001","041196910756","Mozzarella Cheese 200g","CheezCo","Dairy","200 g","block","Mozzarella for pizza","dairy",3.29,"A1-B-3"),
  ("SKU-JCE-APPL-001","036000666667","Apple Juice 1L","CitrusCo","Beverages","1 L","carton","100% apple juice","beverage",2.79,"A5-A-2"),
  ("SKU-CHP-BBQ-001","036000888889","BBQ Chips 150g","Crunchy","Snacks","150 g","bag","Smoky BBQ chips","snack",2.19,"A6-A-2"),
  ("SKU-PSTA-SAU-ALF-001","036000444446","Alfredo Sauce 450g","Saucy","Pantry","450 g","jar","Creamy alfredo sauce","pantry,dairy",3.99,"A4-A-3"),
  ("SKU-GF-PAST-SP-001","036000333336","Gluten-Free Spaghetti 400g","PastaVita GF","Pantry","400 g","box","Gluten-free spaghetti","pantry,gluten-free",2.89,"A2-B-3"),
  ("SKU-GF-BRD-MLT-001","036000222223","Gluten-Free Multigrain Bread","BakeHouse GF","Bakery","650 g","loaf","GF multigrain loaf","bakery,gluten-free",4.29,"A2-B-3"),
  ("SKU-SODA-ZERO-001","036000777778","Zero Sugar Cola 1.5L","FizzUp","Beverages","1.5 L","bottle","Zero sugar cola","beverage,zero-sugar",1.59,"A5-B-3"),
  ("SKU-NUT-CASH-001","036000999998","Roasted Cashews 200g","Nutri","Snacks","200 g","pack","Lightly salted cashews","snack,gluten-free",5.49,"A6-A-2"),
  ("SKU-FRZ-MIX-VEG-001","035000111112","Frozen Mixed Veg 1kg","FreezeFresh","Frozen","1 kg","bag","Mixed peas, carrots, corn","frozen,vegan",2.49,"A7-A-2"),
  ("SKU-ICE-CHO-001","035000222223","Chocolate Ice Cream 1L","Creamy","Frozen","1 L","tub","Chocolate ice cream","frozen,dairy",4.19,"A7-B-3")
]

def ensure_dir():
    os.makedirs(DB_DIR, exist_ok=True)

def connect_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def bootstrap_schema(conn):
    conn.executescript(SCHEMA_SQL)
    conn.commit()

def upsert_categories(conn):
    cur = conn.cursor()
    # Insert roots
    for name, parent in CATEGORIES:
        if parent is None:
            cur.execute("INSERT OR IGNORE INTO categories (category_name) VALUES (?)", (name,))
    conn.commit()
    # Map
    rows = conn.execute("SELECT category_id, category_name FROM categories").fetchall()
    name_to_id = {r["category_name"]: r["category_id"] for r in rows}
    # Insert children
    for name, parent in CATEGORIES:
        if parent:
            cur.execute(
                "INSERT OR IGNORE INTO categories (category_name, parent_id) VALUES (?, ?)",
                (name, name_to_id.get(parent)),
            )
    conn.commit()

def upsert_shelves(conn):
    cur = conn.cursor()
    for aisle, bay, shelf_number, notes in SHELVES:
        cur.execute(
            "INSERT OR IGNORE INTO shelves (aisle, bay, shelf_number, notes) VALUES (?, ?, ?, ?)",
            (aisle, bay, shelf_number, notes),
        )
    conn.commit()

def shelf_lookup(conn, loc_code: str):
    try:
        part_a, part_b, part_shelf = loc_code.split("-")
        aisle_num = part_a.lstrip("A")
        aisle = f"Aisle {aisle_num}"
        bay = f"Bay {part_b}"
        shelf_number = int(part_shelf)
    except Exception:
        return None
    r = conn.execute(
        "SELECT shelf_id FROM shelves WHERE aisle=? AND bay=? AND shelf_number=? LIMIT 1",
        (aisle, bay, shelf_number),
    ).fetchone()
    return r["shelf_id"] if r else None

def upsert_products_and_inventory(conn):
    cur = conn.cursor()
    # Category map
    cmap = {r["category_name"]: r["category_id"] for r in conn.execute("SELECT category_id, category_name FROM categories")}
    # Insert/Update products
    for sku, upc, name, brand, cat_name, unit_size, unit_type, desc, tags, price, loc_key in PRODUCTS:
        category_id = cmap.get(cat_name)
        cur.execute(
            """
            INSERT INTO products
              (sku, upc, product_name, brand, category_id, unit_size, unit_type, description, tags, price)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(sku) DO UPDATE SET
              upc=excluded.upc,
              product_name=excluded.product_name,
              brand=excluded.brand,
              category_id=excluded.category_id,
              unit_size=excluded.unit_size,
              unit_type=excluded.unit_type,
              description=excluded.description,
              tags=excluded.tags,
              price=excluded.price,
              updated_at=datetime('now')
            """,
            (sku, upc, name, brand, category_id, unit_size, unit_type, desc, tags, price),
        )
        pid = conn.execute("SELECT product_id FROM products WHERE sku=?", (sku,)).fetchone()["product_id"]

        # Inventory upsert (product_id is UNIQUE)
        current = 12 if ("ICE" not in sku and "FRZ" not in sku) else 8
        min_s, max_s, reorder = 4, 48, 6
        cur.execute(
            """
            INSERT INTO inventory (product_id, current_stock, min_stock, max_stock, reorder_point, last_updated)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(product_id) DO UPDATE SET
              current_stock=excluded.current_stock,
              min_stock=excluded.min_stock,
              max_stock=excluded.max_stock,
              reorder_point=excluded.reorder_point,
              last_updated=excluded.last_updated
            """,
            (pid, current, min_s, max_s, reorder, datetime.now(UTC).isoformat(timespec="seconds")),
        )

        # Location mapping
        sid = shelf_lookup(conn, loc_key)
        if sid:
            cur.execute(
                "INSERT OR IGNORE INTO product_locations (product_id, shelf_id) VALUES (?, ?)",
                (pid, sid),
            )
    conn.commit()

def main():
    ensure_dir()
    # remove existing DB if you explicitly want a clean seed each run (dev only)
    # if os.path.exists(DB_PATH): os.remove(DB_PATH)
    with connect_db() as conn:
        bootstrap_schema(conn)
        upsert_categories(conn)
        upsert_shelves(conn)
        upsert_products_and_inventory(conn)
    print(f"Database created and seeded at: {DB_PATH}")

if __name__ == "__main__":
    main()