# Odoo shell script. load_fayetteville.sh runs this. Do not start it by hand
# unless you are already in an Odoo shell for CateringOps.
import csv
import os

APPLY = os.environ.get("FAY_APPLY") == "1"
FORCE_PRICES = os.environ.get("FAY_FORCE_PRICES") == "1"
CSV_PATH = os.environ.get("FAY_CSV") or "/opt/cateringproject/deploy/lightsail/fayetteville_products.csv"
TAX_NAME = "Fayetteville prepared food 11.75%"
TAX_GROUP_NAME = "Fayetteville prepared food"
COMPANY_NAME = "Fayetteville"
LITTLE_ROCK_NAME = "Little Rock"

Company = env["res.company"].with_context(active_test=False)
fay_recs = Company.search([("name", "=", COMPANY_NAME)])
if len(fay_recs) != 1:
    raise SystemExit(
        "Expected exactly one company named Fayetteville, found %s. Nothing was changed."
        % len(fay_recs)
    )
fay = fay_recs[0]
little_rock = Company.search([("name", "=", LITTLE_ROCK_NAME)], limit=1)

def _catering_role_vals(default_code):
    """Map FAY- codes to catering roles. Runtime pricing uses these fields."""
    roles = {
        "FAY-BUFFET": ("main", "buffet", False),
        "FAY-BYOP": ("main", "byop", False),
        "FAY-GREEK-CG": ("main", "greek_salad", False),
        "FAY-BAKLAVA": ("dessert", False, "baklava"),
        "FAY-BAKLAVA-MINI": ("dessert", False, "mini_baklava"),
        "FAY-TRIANGLES": ("dessert", False, "dessert_triangle"),
        "FAY-COOKIE": ("dessert", False, "cookie"),
        "FAY-TEA-SWEET": ("tea_sweet", False, "sweet_tea"),
        "FAY-TEA-UNSWEET": ("tea_unsweet", False, "unsweet_tea"),
        "FAY-DELIVERY": ("delivery", False, False),
        "FAY-HUMMUS-ADDON": ("hummus_addon", False, False),
        "FAY-PREMIUM-MEAT": ("premium_meat", False, False),
        "FAY-INDIV-PACK": ("packaging", False, False),
    }
    spec = roles.get(default_code)
    units = {
        "FAY-SPINACH-SM": ("platter", 10),
        "FAY-SPINACH-LG": ("platter", 11),
        "FAY-VEG-SM": ("platter", 12),
        "FAY-VEG-LG": ("platter", 13),
        "FAY-DOLMA-SM": ("platter", 14),
        "FAY-DOLMA-LG": ("platter", 15),
        "FAY-RICE-SM": ("platter", 16),
        "FAY-RICE-LG": ("platter", 17),
        "FAY-PITA-SM": ("platter", 18),
        "FAY-PITA-LG": ("platter", 19),
        "FAY-SIGSAL-SM": ("platter", 20),
        "FAY-SIGSAL-LG": ("platter", 21),
        "FAY-DOLMA-EA": ("each", 22),
        "FAY-SPINACH-EA": ("each", 23),
        "FAY-HUMMUS-LB": ("lb", 30),
        "FAY-TZATZIKI-LB": ("lb", 31),
        "FAY-GYRO-LB": ("lb", 32),
        "FAY-POTATO-LB": ("lb", 33),
        "FAY-SOUP-QT": ("quart", 34),
        "FAY-COOKIE": ("each", 40),
        "FAY-BAKLAVA": ("each", 41),
        "FAY-BAKLAVA-MINI": ("each", 42),
        "FAY-TRIANGLES": ("each", 43),
        "FAY-TEA-SWEET": ("gallon", 50),
        "FAY-TEA-UNSWEET": ("gallon", 51),
        "FAY-WATER": ("each", 52),
        "FAY-HOTSAUCE": ("each", 60),
        "FAY-DRESSING": ("each", 61),
    }
    kitchen = units.get(default_code)
    if not spec:
        return {
            "catering_role": "extra",
            "catering_package_type_id": False,
            "catering_sheet_code": False,
            "catering_kitchen_unit": kitchen[0] if kitchen else False,
            "catering_menu_sequence": kitchen[1] if kitchen else 100,
        }
    role, package_code, sheet_code = spec
    package_id = False
    if package_code:
        package = env["catering.package.type"].search([("code", "=", package_code)], limit=1)
        package_id = package.id if package else False
    return {
        "catering_role": role,
        "catering_package_type_id": package_id,
        "catering_sheet_code": sheet_code or False,
        "catering_kitchen_unit": kitchen[0] if kitchen else False,
        "catering_menu_sequence": kitchen[1] if kitchen else 100,
    }


print("Mode: %s" % ("apply" if APPLY else "preview"))
print("Fayetteville company id: %s" % fay.id)
if little_rock:
    print("Little Rock company id: %s. Little Rock records are not changed." % little_rock.id)

rows = []
skipped = []
with open(CSV_PATH, newline="", encoding="utf-8") as handle:
    for row in csv.DictReader(handle):
        enabled = (row.get("enabled") or "").strip() == "1"
        price = (row.get("price") or "").strip()
        code = (row.get("default_code") or "").strip()
        name = (row.get("name") or "").strip()
        if not enabled or not price:
            skipped.append("%s %s" % (code, name))
            continue
        rows.append({"default_code": code, "name": name, "price": float(price)})

print("Enabled products in CSV: %s" % len(rows))
print("Skipped, price not confirmed:")
for item in skipped:
    print("  %s" % item)

us = env.ref("base.us")
arkansas = env["res.country.state"].search(
    [("code", "=", "AR"), ("country_id", "=", us.id)], limit=1
)
if not arkansas:
    raise SystemExit("Arkansas state record was not found. Nothing was changed.")

partner = fay.partner_id
company_vals = {
    "street": "4201 N Shiloh Dr",
    "street2": "Suite 1380",
    "city": "Fayetteville",
    "state_id": arkansas.id,
    "zip": "72703",
    "country_id": us.id,
    "phone": "(479) 442-4700",
    "email": False,
}
print("Company details to set on Fayetteville:")
print("  street=4201 N Shiloh Dr street2=Suite 1380 city=Fayetteville state=Arkansas zip=72703 country=United States phone=(479) 442-4700 email blank")
if fay.name != COMPANY_NAME:
    print("  company name is already %s and will be left as it is." % fay.name)
else:
    print("  company name stays Fayetteville.")

account_count = env["account.account"].search_count([("company_ids", "in", [fay.id])])
tax_group = env["account.tax.group"].search(
    [("company_id", "=", fay.id), ("name", "=", TAX_GROUP_NAME)], limit=1
)
print("Fayetteville accounts: %s" % account_count)
print("Fayetteville tax group present: %s" % bool(tax_group))

existing_tax = env["account.tax"].search(
    [("company_id", "=", fay.id), ("name", "=", TAX_NAME), ("type_tax_use", "=", "sale")],
    limit=1,
)
print("Fayetteville tax present: %s" % bool(existing_tax))

Product = env["product.template"].with_context(active_test=False)
creates = 0
updates = 0
price_kept = 0
for row in rows:
    product = Product.search(
        [("default_code", "=", row["default_code"]), ("company_id", "=", fay.id)],
        limit=1,
    )
    if not product:
        creates += 1
        print("CREATE %s %s price %s" % (row["default_code"], row["name"], row["price"]))
        continue
    changes = []
    if product.name != row["name"]:
        changes.append("name")
    if product.company_id != fay:
        changes.append("company")
    price_differs = abs((product.list_price or 0.0) - row["price"]) > 0.0001
    if price_differs and not FORCE_PRICES:
        price_kept += 1
        print(
            "KEEP PRICE %s current %s csv %s"
            % (row["default_code"], product.list_price, row["price"])
        )
    elif price_differs:
        changes.append("price")
    if changes:
        updates += 1
        print("UPDATE %s %s" % (row["default_code"], ",".join(changes)))
    else:
        print("UNCHANGED %s" % row["default_code"])

print(
    "Preview summary: create %s, update %s, keep changed price %s, skip %s"
    % (creates, updates, price_kept, len(skipped))
)

if not APPLY:
    print("Preview only. Re-run with --apply to write these changes.")
    raise SystemExit(0)

# Apply company details. Do not rename the company.
partner.write(company_vals)
if fay.country_id != us:
    fay.country_id = us.id

if account_count == 0:
    print(
        "Fayetteville has no chart of accounts. Loading generic_coa because a sales tax needs accounts and invoicing needs journals. generic_coa is already used by the other company and does not install l10n_us."
    )
    env["account.chart.template"].try_loading("generic_coa", fay, install_demo=False)
    env.cr.commit()
    account_count = env["account.account"].search_count([("company_ids", "in", [fay.id])])
    print("Fayetteville accounts after chart load: %s" % account_count)
    if account_count == 0:
        raise SystemExit("Chart load did not create Fayetteville accounts.")

tax_group = env["account.tax.group"].search(
    [("company_id", "=", fay.id), ("name", "=", TAX_GROUP_NAME)], limit=1
)
if not tax_group:
    print("Creating Fayetteville tax group %s." % TAX_GROUP_NAME)
    tax_group = env["account.tax.group"].create(
        {
            "name": TAX_GROUP_NAME,
            "company_id": fay.id,
            "country_id": us.id,
        }
    )

tax = env["account.tax"].search(
    [("company_id", "=", fay.id), ("name", "=", TAX_NAME), ("type_tax_use", "=", "sale")],
    limit=1,
)
tax_vals = {
    "name": TAX_NAME,
    "amount": 11.75,
    "amount_type": "percent",
    "type_tax_use": "sale",
    "price_include_override": "tax_excluded",
    "company_id": fay.id,
    "tax_group_id": tax_group.id,
    "country_id": us.id,
}
if tax:
    tax.write(tax_vals)
    print("Updated tax %s" % TAX_NAME)
else:
    tax = env["account.tax"].create(tax_vals)
    print("Created tax %s" % TAX_NAME)

if fay.account_sale_tax_id != tax:
    fay.account_sale_tax_id = tax.id
    print("Set Fayetteville default sale tax.")

for row in rows:
    product = Product.search(
        [("default_code", "=", row["default_code"]), ("company_id", "=", fay.id)],
        limit=1,
    )
    vals = {
        "name": row["name"],
        "default_code": row["default_code"],
        "type": "service",
        "sale_ok": True,
        "purchase_ok": False,
        "company_id": fay.id,
        "taxes_id": [(6, 0, [tax.id])],
        "invoice_policy": "order",
    }
    vals.update(_catering_role_vals(row["default_code"]))
    if not product:
        vals["list_price"] = row["price"]
        Product.create(vals)
        print("Created %s" % row["default_code"])
        continue
    price_differs = abs((product.list_price or 0.0) - row["price"]) > 0.0001
    if not price_differs or FORCE_PRICES:
        vals["list_price"] = row["price"]
    product.write(vals)
    print("Updated %s" % row["default_code"])

env.cr.commit()
print("Apply finished.")
print("Fayetteville products: %s" % Product.search_count([("company_id", "=", fay.id)]))
