"""Move single-package catering orders onto main and extra rows.

Safe to run twice. Does not add sale order lines, does not change totals,
and does not rewrite existing prep sheets.
"""

import logging

from odoo import SUPERUSER_ID, api

from odoo.addons.catering_ops.product_roles import apply_fayetteville_product_roles

_logger = logging.getLogger(__name__)

DESSERT_FIELDS = (
    ("catering_cookie_qty", "cookie", "Chocolate chip cookie", "each"),
    ("catering_baklava_qty", "baklava", "Baklava", "each"),
    ("catering_mini_baklava_qty", "mini_baklava", "Mini baklava", "each"),
    ("catering_dessert_triangle_qty", "dessert_triangle", "Assorted Dessert Triangles", "each"),
    ("catering_sweet_tea_qty", "sweet_tea", "Sweet tea", "gallon"),
    ("catering_unsweet_tea_qty", "unsweet_tea", "Unsweet tea", "gallon"),
)


def _product_for_sheet(env, company, sheet_code):
    return env["product.product"].search(
        [
            ("catering_sheet_code", "=", sheet_code),
            ("company_id", "=", company.id),
            ("sale_ok", "=", True),
        ],
        limit=1,
    )


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    apply_fayetteville_product_roles(env)

    Order = env["sale.order"].with_context(
        skip_catering_price_sync=True,
        skip_catering_total_refresh=True,
        active_test=False,
    )
    Main = env["catering.order.main"].with_context(skip_catering_price_sync=True)
    Extra = env["catering.order.extra"].with_context(skip_catering_price_sync=True)

    orders = Order.search(
        [
            "|",
            "|",
            ("catering_package_type_id", "!=", False),
            ("catering_cookie_qty", ">", 0),
            "|",
            "|",
            "|",
            "|",
            ("catering_baklava_qty", ">", 0),
            ("catering_mini_baklava_qty", ">", 0),
            ("catering_dessert_triangle_qty", ">", 0),
            ("catering_sweet_tea_qty", ">", 0),
            ("catering_unsweet_tea_qty", ">", 0),
        ]
    )
    moved_mains = 0
    moved_extras = 0
    held_prices = 0
    for order in orders:
        if order.catering_legacy_moved:
            continue
        if order.catering_package_type_id and not order.catering_main_ids:
            hummus = 0
            if order.catering_hummus:
                hummus = order.catering_hummus_qty or order.catering_guest_count or 0
            Main.create(
                {
                    "order_id": order.id,
                    "package_type_id": order.catering_package_type_id.id,
                    "guest_count": order.catering_guest_count or 0,
                    "chicken_count": order.catering_chicken_count or 0,
                    "gyro_count": order.catering_gyro_count or 0,
                    "falafel_count": order.catering_falafel_count or 0,
                    "steak_count": order.catering_steak_count or 0,
                    "salmon_count": order.catering_salmon_count or 0,
                    "lamb_count": order.catering_lamb_count or 0,
                    "hummus_qty": hummus,
                    "price_unit": 0.0,
                }
            )
            row = order.catering_main_ids[:1]
            product = order._catering_product_for_package(order.catering_package_type_id)
            if row and product and not row.price_unit:
                row.with_context(skip_catering_price_sync=True).write(
                    {"price_unit": product.lst_price}
                )
            moved_mains += 1
        existing_codes = set(
            extra.sheet_code for extra in order.catering_extra_ids if extra.sheet_code
        )
        for field_name, sheet_code, label, uom in DESSERT_FIELDS:
            qty = order[field_name] or 0.0
            if qty <= 0 or sheet_code in existing_codes:
                continue
            product = _product_for_sheet(env, order.company_id, sheet_code)
            Extra.create(
                {
                    "order_id": order.id,
                    "product_id": product.id if product else False,
                    "name": product.name if product else label,
                    "quantity": qty,
                    "uom_name": (
                        (product.catering_kitchen_unit if product else "")
                        or uom
                    ),
                    "sheet_code": sheet_code,
                    "price_unit": product.lst_price if product else 0.0,
                    "is_kitchen_note": False,
                }
            )
            moved_extras += 1
        order.catering_legacy_moved = True
        if order.order_line and order.catering_price_sync:
            order.catering_price_sync = False
            held_prices += 1
        elif not order.order_line and not order.catering_price_sync:
            # New installs default sync on. Leave a migrated empty order able
            # to build prices on the next save only when it never had lines.
            pass

    # Existing orders should not pick up Delivery just because the new default
    # is used on the Catering Ops menu. The field default is already False.
    _logger.info(
        "catering_ops 18.0.1.12.0 migrated mains %s extras %s held priced orders %s from %s",
        moved_mains,
        moved_extras,
        held_prices,
        version,
    )
