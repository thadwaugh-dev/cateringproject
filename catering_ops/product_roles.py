"""Fayetteville product roles. Runtime pricing uses these fields, not names."""

# default_code -> (role, package xmlid or False, sheet code or False)
FAYETTEVILLE_PRODUCT_ROLES = {
    "FAY-BUFFET": ("main", "catering_ops.package_type_buffet", False),
    "FAY-BYOP": ("main", "catering_ops.package_type_byop", False),
    "FAY-GREEK-CG": ("main", "catering_ops.package_type_greek_salad", False),
    "FAY-SPINACH-SM": ("extra", False, False),
    "FAY-SPINACH-LG": ("extra", False, False),
    "FAY-VEG-SM": ("extra", False, False),
    "FAY-VEG-LG": ("extra", False, False),
    "FAY-DOLMA-SM": ("extra", False, False),
    "FAY-DOLMA-LG": ("extra", False, False),
    "FAY-RICE-SM": ("extra", False, False),
    "FAY-RICE-LG": ("extra", False, False),
    "FAY-PITA-SM": ("extra", False, False),
    "FAY-PITA-LG": ("extra", False, False),
    "FAY-SIGSAL-SM": ("extra", False, False),
    "FAY-SIGSAL-LG": ("extra", False, False),
    "FAY-HUMMUS-LB": ("extra", False, False),
    "FAY-TZATZIKI-LB": ("extra", False, False),
    "FAY-GYRO-LB": ("extra", False, False),
    "FAY-POTATO-LB": ("extra", False, False),
    "FAY-SOUP-QT": ("extra", False, False),
    "FAY-DOLMA-EA": ("extra", False, False),
    "FAY-SPINACH-EA": ("extra", False, False),
    "FAY-BAKLAVA": ("dessert", False, "baklava"),
    "FAY-BAKLAVA-MINI": ("dessert", False, "mini_baklava"),
    "FAY-TRIANGLES": ("dessert", False, "dessert_triangle"),
    "FAY-COOKIE": ("dessert", False, "cookie"),
    "FAY-TEA-SWEET": ("tea_sweet", False, "sweet_tea"),
    "FAY-TEA-UNSWEET": ("tea_unsweet", False, "unsweet_tea"),
    "FAY-WATER": ("extra", False, False),
    "FAY-HOTSAUCE": ("extra", False, False),
    "FAY-DRESSING": ("extra", False, False),
    "FAY-DELIVERY": ("delivery", False, False),
    "FAY-HUMMUS-ADDON": ("hummus_addon", False, False),
    "FAY-PREMIUM-MEAT": ("premium_meat", False, False),
    "FAY-INDIV-PACK": ("packaging", False, False),
}

EXTRA_ROLES = ("extra", "dessert", "tea_sweet", "tea_unsweet")
SHEET_DESSERT_CODES = ("cookie", "baklava", "mini_baklava", "dessert_triangle")
SHEET_TEA_CODES = ("sweet_tea", "unsweet_tea")


def role_vals_for_code(env, default_code):
    spec = FAYETTEVILLE_PRODUCT_ROLES.get(default_code or "")
    if not spec:
        return {}
    role, package_xmlid, sheet_code = spec
    vals = {
        "catering_role": role,
        "catering_sheet_code": sheet_code or False,
        "catering_package_type_id": False,
    }
    if package_xmlid:
        package = env.ref(package_xmlid, raise_if_not_found=False)
        vals["catering_package_type_id"] = package.id if package else False
    return vals


def apply_fayetteville_product_roles(env):
    """Set roles on Fayetteville products by FAY- code. Safe to run twice."""
    company = env["res.company"].search([("name", "=", "Fayetteville")], limit=1)
    if not company:
        return 0
    Product = env["product.template"].with_context(active_test=False)
    updated = 0
    for code in FAYETTEVILLE_PRODUCT_ROLES:
        products = Product.search(
            [("default_code", "=", code), ("company_id", "=", company.id)]
        )
        vals = role_vals_for_code(env, code)
        for product in products:
            product.write(vals)
            updated += 1
    return updated
