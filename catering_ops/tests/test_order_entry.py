"""Catering order entry: mains, extras, automatic prices, and sheets."""

from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged

from odoo.addons.catering_ops.product_roles import (
    FAYETTEVILLE_KITCHEN_UNITS,
    FAYETTEVILLE_PRODUCT_ROLES,
)


PRODUCTS = [
    ("FAY-BUFFET", "Little Greek Buffet", 13.99),
    ("FAY-BYOP", "Build Your Own Pita Bar", 11.99),
    ("FAY-GREEK-CG", "Greek Salad with Chicken or Gyro", 11.99),
    ("FAY-SPINACH-SM", "Spinach Pie Platter small (16 pc)", 25.00),
    ("FAY-DOLMA-EA", "Dolmades each", 2.49),
    ("FAY-BAKLAVA", "Baklava full per guest", 3.49),
    ("FAY-BAKLAVA-MINI", "Baklava mini per guest", 1.99),
    ("FAY-TRIANGLES", "Assorted Dessert Triangles per guest", 2.99),
    ("FAY-COOKIE", "Chocolate Chip Cookie each", 1.25),
    ("FAY-TEA-SWEET", "Iced Tea sweet per gallon", 10.00),
    ("FAY-TEA-UNSWEET", "Iced Tea unsweet per gallon", 10.00),
    ("FAY-WATER", "Bottled Water", 1.99),
    ("FAY-HOTSAUCE", "Bottle of Hot Sauce", 5.99),
    ("FAY-DELIVERY", "Delivery Fee", 25.00),
    ("FAY-HUMMUS-ADDON", "Hummus add-on per guest", 1.49),
    ("FAY-PREMIUM-MEAT", "Premium meat extra charge per guest", 2.49),
    ("FAY-INDIV-PACK", "Individual packaging extra charge per guest", 0.50),
]


@tagged("catering_ops", "post_install", "-at_install")
class TestCateringOrderEntry(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.company"].create(
            {"name": "PRACTICE Fayetteville Entry Test"}
        )
        cls.env.user.company_ids = [(4, cls.company.id)]
        us = cls.env.ref("base.us")
        tax_group = cls.env["account.tax.group"].create(
            {
                "name": "PRACTICE food",
                "company_id": cls.company.id,
                "country_id": us.id,
            }
        )
        cls.tax = cls.env["account.tax"].create(
            {
                "name": "PRACTICE food 11.75%",
                "amount": 11.75,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "price_include_override": "tax_excluded",
                "company_id": cls.company.id,
                "tax_group_id": tax_group.id,
                "country_id": us.id,
            }
        )
        cls.company.account_sale_tax_id = cls.tax
        cls.products = {}
        for code, name, price in PRODUCTS:
            role, package_xmlid, sheet = FAYETTEVILLE_PRODUCT_ROLES[code]
            package = (
                cls.env.ref(package_xmlid) if package_xmlid else cls.env["catering.package.type"]
            )
            tmpl = cls.env["product.template"].with_company(cls.company).create(
                {
                    "name": name,
                    "default_code": code,
                    "list_price": price,
                    "type": "service",
                    "sale_ok": True,
                    "company_id": cls.company.id,
                    "taxes_id": [(6, 0, [cls.tax.id])],
                    "catering_role": role,
                    "catering_package_type_id": package.id if package else False,
                    "catering_sheet_code": sheet or False,
                    "catering_kitchen_unit": (
                        FAYETTEVILLE_KITCHEN_UNITS.get(code) or (False, 100)
                    )[0],
                    "catering_menu_sequence": (
                        FAYETTEVILLE_KITCHEN_UNITS.get(code) or (False, 100)
                    )[1],
                }
            )
            cls.products[code] = tmpl.product_variant_id
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "PRACTICE Client",
                "company_id": cls.company.id,
                "customer_rank": 1,
            }
        )
        cls.venue = cls.env["catering.venue"].create(
            {
                "name": "PRACTICE Venue",
                "company_id": cls.company.id,
                "street": "1 Practice Street",
                "city": "Fayetteville",
                "zip": "72701",
            }
        )
        cls.buffet = cls.env.ref("catering_ops.package_type_buffet")
        cls.byop = cls.env.ref("catering_ops.package_type_byop")
        cls.rock = cls.env["res.company"].create(
            {"name": "PRACTICE Little Rock Entry Test"}
        )
        cls.env.user.company_ids = [(4, cls.rock.id)]

    def _order(self, company=None, delivery=True):
        company = company or self.company
        return (
            self.env["sale.order"]
            .with_company(company)
            .create(
                {
                    "partner_id": self.partner.id,
                    "company_id": company.id,
                    "catering_venue_id": self.venue.id
                    if company == self.company
                    else self.env["catering.venue"]
                    .create({"name": "PRACTICE Rock Venue", "company_id": company.id})
                    .id,
                    "catering_delivery": delivery,
                }
            )
        )

    def _main(self, order, package, guests, **counts):
        vals = {
            "order_id": order.id,
            "package_type_id": package.id,
            "guest_count": guests,
            "chicken_count": counts.get("chicken", 0),
            "gyro_count": counts.get("gyro", 0),
            "falafel_count": counts.get("falafel", 0),
            "steak_count": counts.get("steak", 0),
            "salmon_count": counts.get("salmon", 0),
            "lamb_count": counts.get("lamb", 0),
            "hummus_qty": counts.get("hummus", 0),
        }
        return self.env["catering.order.main"].create(vals)

    def _extra(self, order, code, qty):
        return self.env["catering.order.extra"].create(
            {
                "order_id": order.id,
                "product_id": self.products[code].id,
                "quantity": qty,
            }
        )

    def _money(self, order):
        return (
            round(order.amount_untaxed, 2),
            round(order.amount_tax, 2),
            round(order.amount_total, 2),
        )

    def _sheet_qty(self, order, sheet, code):
        lines = (
            order.catering_food_sheet_id.line_ids
            if sheet == "food"
            else order.catering_driver_sheet_id.line_ids
        )
        return sum(lines.filtered(lambda line: line.item_code == code).mapped("quantity"))

    def test_buffet_20_prices_and_guest_change(self):
        order = self._order()
        self._main(
            order,
            self.buffet,
            20,
            chicken=8,
            gyro=4,
            falafel=3,
            steak=2,
            salmon=2,
            lamb=1,
            hummus=20,
        )
        order.write({"catering_packaging": True})
        for code, qty in (
            ("FAY-COOKIE", 20),
            ("FAY-BAKLAVA", 10),
            ("FAY-TRIANGLES", 5),
            ("FAY-TEA-SWEET", 2),
            ("FAY-TEA-UNSWEET", 1),
            ("FAY-SPINACH-SM", 1),
            ("FAY-DOLMA-EA", 20),
            ("FAY-WATER", 24),
            ("FAY-HOTSAUCE", 1),
        ):
            self._extra(order, code, qty)
        self.assertEqual(self._money(order), (590.45, 69.39, 659.84))
        self.assertEqual(order.catering_guest_count, 20)
        generated = order.order_line.filtered("catering_generated")
        self.assertEqual(len(generated), len(order.order_line))

        order.action_compute_catering_prep()
        self.assertEqual(self._sheet_qty(order, "food", "chicken_skewer"), 16)
        self.assertEqual(self._sheet_qty(order, "food", "gyro_oz"), 1.5)
        self.assertEqual(self._sheet_qty(order, "food", "falafel_ball"), 15)
        self.assertEqual(self._sheet_qty(order, "food", "steak_skewer"), 4)
        self.assertEqual(self._sheet_qty(order, "food", "salmon_skewer"), 4)
        self.assertEqual(self._sheet_qty(order, "food", "lamb_skewer"), 2)
        self.assertEqual(self._sheet_qty(order, "food", "hummus_lb"), 2)
        self.assertEqual(self._sheet_qty(order, "food", "cookie"), 20)
        self.assertEqual(self._sheet_qty(order, "food", "baklava"), 10)
        self.assertEqual(self._sheet_qty(order, "food", "dessert_triangle"), 5)
        self.assertEqual(self._sheet_qty(order, "driver", "dessert_plate"), 35)
        self.assertEqual(self._sheet_qty(order, "food", "sweet_tea"), 2)
        self.assertEqual(self._sheet_qty(order, "food", "unsweet_tea"), 1)
        self.assertEqual(self._sheet_qty(order, "driver", "cup"), 30)
        self.assertEqual(self._sheet_qty(order, "driver", "ice"), 3)
        self.assertEqual(self._sheet_qty(order, "driver", "sweetener"), 1)
        self.assertEqual(self._sheet_qty(order, "driver", "plate"), 20)
        extras = order.catering_food_sheet_id.line_ids.filtered(
            lambda line: line.item_code == "order_extra"
        )
        extra_names = " ".join(extras.mapped("name"))
        self.assertIn("Spinach Pie Platter small", extra_names)
        self.assertIn("Dolmades each", extra_names)
        self.assertNotIn("Chocolate Chip Cookie", extra_names)

        row = order.catering_main_ids
        row.write(
            {
                "guest_count": 24,
                "chicken_count": 10,
                "gyro_count": 5,
                "falafel_count": 4,
            }
        )
        self.assertEqual(row.hummus_qty, 20)
        self.assertEqual(order.catering_guest_count, 24)
        self.assertEqual(order.catering_packaging_qty, 24)
        self.assertEqual(self._money(order), (648.41, 76.19, 724.60))

    def test_pita_bar_12(self):
        order = self._order()
        self._main(order, self.byop, 12, chicken=6, gyro=4, falafel=2, hummus=6)
        self._extra(order, "FAY-BAKLAVA-MINI", 12)
        self._extra(order, "FAY-TEA-SWEET", 1)
        self.assertEqual(self._money(order), (211.70, 24.89, 236.59))

    def test_two_mains_combined_sheets(self):
        order = self._order()
        self._main(order, self.buffet, 20, chicken=12, gyro=8)
        self._main(order, self.byop, 12, chicken=6, gyro=6)
        self.assertEqual(order.catering_guest_count, 32)
        self.assertEqual(self._money(order), (448.68, 52.73, 501.41))
        order.action_compute_catering_prep()
        self.assertEqual(
            order.catering_food_sheet_id.header_mains,
            "Little Greek Buffet 20, Build Your Own Pita Bar 12",
        )
        self.assertEqual(
            order.catering_driver_sheet_id.header_mains,
            "Little Greek Buffet 20, Build Your Own Pita Bar 12",
        )
        # Hand-worked combined quantities.
        self.assertEqual(self._sheet_qty(order, "food", "chicken_skewer"), 24)
        self.assertEqual(self._sheet_qty(order, "food", "chicken_breast"), 6)
        self.assertAlmostEqual(self._sheet_qty(order, "food", "gyro_oz"), 4.875)
        self.assertEqual(self._sheet_qty(order, "food", "rice_scoop"), 20)
        self.assertEqual(self._sheet_qty(order, "food", "pita_grilled"), 5)
        self.assertEqual(self._sheet_qty(order, "food", "pita_fried"), 5)
        self.assertEqual(self._sheet_qty(order, "food", "pita_whole"), 12)
        self.assertAlmostEqual(self._sheet_qty(order, "food", "tzatziki_lb"), 3.2)
        self.assertAlmostEqual(self._sheet_qty(order, "food", "dressing_lb"), 3.2)
        self.assertAlmostEqual(self._sheet_qty(order, "food", "salad_pan"), 1.6)
        self.assertEqual(self._sheet_qty(order, "food", "byop_lettuce"), 12)
        self.assertEqual(self._sheet_qty(order, "food", "byop_tomato"), 24)
        self.assertEqual(self._sheet_qty(order, "food", "byop_onion"), 36)
        self.assertEqual(self._sheet_qty(order, "driver", "plate"), 32)
        self.assertEqual(self._sheet_qty(order, "driver", "napkin"), 32)
        self.assertEqual(self._sheet_qty(order, "driver", "plasticware"), 32)
        self.assertEqual(self._sheet_qty(order, "driver", "tongs"), 8)
        self.assertEqual(self._sheet_qty(order, "driver", "small_spoon"), 2)
        self.assertEqual(self._sheet_qty(order, "driver", "medium_spoon"), 1)

    def test_repeated_saves_do_not_duplicate_lines(self):
        order = self._order()
        self._main(order, self.buffet, 10, chicken=10)
        order.write({"catering_delivery": True})
        order.write({"catering_delivery": True})
        self.assertEqual(len(order.order_line.filtered("catering_generated")), 2)

    def test_remove_row_and_change_quantity(self):
        order = self._order(delivery=False)
        buffet = self._main(order, self.buffet, 10, chicken=10)
        pita = self._main(order, self.byop, 4, chicken=4)
        self.assertEqual(len(order.order_line), 2)
        pita.unlink()
        self.assertEqual(len(order.order_line), 1)
        buffet.write({"guest_count": 12, "chicken_count": 12})
        self.assertEqual(order.order_line.product_uom_qty, 12)

    def test_hand_added_line_is_left_alone(self):
        order = self._order(delivery=False)
        self._main(order, self.buffet, 10, chicken=10)
        hand = self.env["sale.order.line"].create(
            {
                "order_id": order.id,
                "product_id": self.products["FAY-WATER"].id,
                "product_uom_qty": 3,
                "price_unit": 1.50,
            }
        )
        order.write({"catering_delivery": True})
        self.assertTrue(hand.exists())
        self.assertEqual(hand.price_unit, 1.50)
        self.assertFalse(hand.catering_generated)
        self.assertEqual(hand.product_uom_qty, 3)

    def test_hand_changed_price_and_tax_are_kept(self):
        order = self._order(delivery=False)
        row = self._main(order, self.buffet, 10, chicken=10)
        line = order.order_line.filtered(lambda item: item.catering_source == "main")
        other_tax = self.env["account.tax"].create(
            {
                "name": "PRACTICE other tax",
                "amount": 5.0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "company_id": self.company.id,
                "tax_group_id": self.tax.tax_group_id.id,
                "country_id": self.env.ref("base.us").id,
            }
        )
        line.write({"price_unit": 12.00, "discount": 10.0, "tax_id": [(6, 0, [other_tax.id])]})
        row.write({"guest_count": 11, "chicken_count": 11})
        line.invalidate_recordset()
        self.assertEqual(line.product_uom_qty, 11)
        self.assertEqual(line.price_unit, 12.00)
        self.assertEqual(line.discount, 10.0)
        self.assertEqual(line.tax_id, other_tax)
        order.action_catering_use_menu_prices()
        line.invalidate_recordset()
        self.assertEqual(line.price_unit, 13.99)
        self.assertEqual(line.discount, 0.0)

    def test_untick_delivery_removes_the_fee(self):
        order = self._order(delivery=True)
        self._main(order, self.buffet, 10, chicken=10)
        self.assertTrue(order.order_line.filtered(lambda line: line.catering_source == "delivery"))
        order.write({"catering_delivery": False})
        self.assertFalse(order.order_line.filtered(lambda line: line.catering_source == "delivery"))

    def test_extras_only_order_computes_and_can_charge_check(self):
        order = self._order(delivery=False)
        self._extra(order, "FAY-WATER", 6)
        self.assertFalse(order.catering_main_ids)
        self.assertTrue(order.catering_is_order)
        order.action_compute_catering_prep()
        self.assertTrue(order.catering_food_sheet_id)
        order._catering_check_can_charge()
        self.assertEqual(round(order.amount_untaxed, 2), 11.94)

    def test_confirm_then_edit_updates_quantity(self):
        order = self._order(delivery=False)
        row = self._main(order, self.buffet, 10, chicken=10)
        order.action_confirm()
        row.write({"guest_count": 12, "chicken_count": 12})
        line = order.order_line.filtered(lambda item: item.catering_source == "main")
        self.assertEqual(line.product_uom_qty, 12)

    def test_invoiced_order_stops_with_plain_english(self):
        self.env["account.chart.template"].try_loading(
            "generic_coa", self.company, install_demo=False
        )
        order = self._order(delivery=False)
        row = self._main(order, self.buffet, 10, chicken=10)
        order.action_confirm()
        invoice = order._create_invoices()
        self.assertTrue(invoice)
        with self.assertRaises(UserError) as caught:
            row.write({"guest_count": 12, "chicken_count": 12})
        self.assertIn("invoice", str(caught.exception).lower())
        line = order.order_line.filtered(lambda item: item.catering_source == "main")
        self.assertEqual(line.product_uom_qty, 10)

    def test_cancelled_order_stops_with_plain_english(self):
        order = self._order(delivery=False)
        row = self._main(order, self.buffet, 10, chicken=10)
        order.action_cancel()
        with self.assertRaises(UserError) as caught:
            row.write({"guest_count": 12, "chicken_count": 12})
        self.assertIn("cancelled", str(caught.exception).lower())

    def test_locked_order_stops_with_plain_english(self):
        order = self._order(delivery=False)
        row = self._main(order, self.buffet, 10, chicken=10)
        order.action_lock()
        with self.assertRaises(UserError) as caught:
            row.write({"guest_count": 12, "chicken_count": 12})
        self.assertIn("locked", str(caught.exception).lower())

    def test_duplicate_order_rebuilds_prices_once(self):
        order = self._order()
        self._main(order, self.buffet, 10, chicken=10, hummus=10)
        copy = order.copy()
        self.assertEqual(len(copy.catering_main_ids), 1)
        self.assertEqual(
            len(copy.order_line.filtered("catering_generated")),
            len(order.order_line.filtered("catering_generated")),
        )
        self.assertEqual(round(copy.amount_total, 2), round(order.amount_total, 2))

    def test_little_rock_without_products_saves_and_warns(self):
        venue = self.env["catering.venue"].create(
            {"name": "PRACTICE Rock Venue", "company_id": self.rock.id}
        )
        partner = self.env["res.partner"].create(
            {"name": "PRACTICE Rock Client", "company_id": self.rock.id}
        )
        order = (
            self.env["sale.order"]
            .with_company(self.rock)
            .create(
                {
                    "partner_id": partner.id,
                    "company_id": self.rock.id,
                    "catering_venue_id": venue.id,
                    "catering_delivery": True,
                }
            )
        )
        self.env["catering.order.main"].create(
            {
                "order_id": order.id,
                "package_type_id": self.buffet.id,
                "guest_count": 8,
                "chicken_count": 8,
            }
        )
        self.assertFalse(order.order_line)
        self.assertIn("No price", order.catering_price_notice or "")
        order.action_compute_catering_prep()
        self.assertTrue(order.catering_food_sheet_id.line_ids)
        fay_product = self.products["FAY-BUFFET"]
        self.assertEqual(fay_product.company_id, self.company)
        found = self.env["product.product"].search(
            [
                ("catering_role", "=", "main"),
                ("company_id", "=", self.rock.id),
            ]
        )
        self.assertFalse(found)

    def test_hummus_above_row_guests_is_rejected(self):
        order = self._order(delivery=False)
        with self.assertRaises(ValidationError):
            self._main(order, self.buffet, 10, chicken=10, hummus=11)

    def test_product_price_change_does_not_reprice_saved_order(self):
        order = self._order(delivery=False)
        self._main(order, self.buffet, 10, chicken=10)
        line = order.order_line.filtered(lambda item: item.catering_source == "main")
        self.assertEqual(line.price_unit, 13.99)
        self.products["FAY-BUFFET"].lst_price = 20.00
        order.write({"catering_needs_ice": True})
        line.invalidate_recordset()
        self.assertEqual(line.price_unit, 13.99)
        self.products["FAY-BUFFET"].lst_price = 13.99

    def test_menu_choice_label_includes_price(self):
        product = self.products["FAY-COOKIE"].with_context(catering_menu_choice=True)
        product.invalidate_recordset(["display_name"])
        self.assertIn("1.25", product.display_name)

    def test_build_prices_adopts_existing_line(self):
        order = self._order(delivery=False)
        self._main(order, self.buffet, 10, chicken=10)
        order.order_line.with_context(skip_catering_price_sync=True).write(
            {"catering_generated": False, "catering_source": False, "catering_main_id": False}
        )
        order.with_context(skip_catering_price_sync=True).write({"catering_price_sync": False})
        before = order.order_line
        order.action_catering_build_prices()
        self.assertEqual(order.order_line, before)
        self.assertTrue(order.order_line.catering_generated)
        self.assertEqual(order.order_line.product_uom_qty, 10)

    def _assert_price_agrees(self, row, line, price):
        row.invalidate_recordset()
        line.invalidate_recordset()
        line.order_id.invalidate_recordset()
        self.assertAlmostEqual(row.price_unit, price, places=2)
        self.assertAlmostEqual(row.price_subtotal, price * (row.guest_count if "guest_count" in row._fields else row.quantity), places=2)
        self.assertAlmostEqual(line.price_unit, price, places=2)

    def test_main_special_price_then_second_catering_edit(self):
        order = self._order(delivery=False)
        row = self._main(order, self.buffet, 10, chicken=10)
        row.write({"price_unit": 12.00, "price_manual": True})
        line = order.order_line.filtered(lambda item: item.catering_source == "main")
        self._assert_price_agrees(row, line, 12.00)
        row.write({"price_unit": 11.00, "price_manual": True})
        self._assert_price_agrees(row, line, 11.00)
        self.assertAlmostEqual(order.amount_untaxed, 110.00, places=2)

    def test_extra_special_price_then_second_catering_edit(self):
        order = self._order(delivery=False)
        extra = self._extra(order, "FAY-WATER", 2)
        extra.write({"price_unit": 1.50, "price_manual": True})
        line = order.order_line.filtered(lambda item: item.catering_source == "extra")
        self._assert_price_agrees(extra, line, 1.50)
        extra.write({"price_unit": 1.25, "price_manual": True})
        self._assert_price_agrees(extra, line, 1.25)
        self.assertAlmostEqual(order.amount_untaxed, 2.50, places=2)

    def test_order_line_price_then_catering_row_price_wins(self):
        order = self._order(delivery=False)
        row = self._main(order, self.buffet, 10, chicken=10)
        line = order.order_line.filtered(lambda item: item.catering_source == "main")
        line.write({"price_unit": 12.00})
        self._assert_price_agrees(row, line, 12.00)
        row.write({"price_unit": 10.50, "price_manual": True})
        self._assert_price_agrees(row, line, 10.50)
        extra = self._extra(order, "FAY-COOKIE", 4)
        extra_line = order.order_line.filtered(lambda item: item.catering_source == "extra")
        extra_line.write({"price_unit": 1.00})
        self._assert_price_agrees(extra, extra_line, 1.00)
        extra.write({"price_unit": 0.80, "price_manual": True})
        self._assert_price_agrees(extra, extra_line, 0.80)

    def test_menu_price_button_restores_row_and_line(self):
        order = self._order(delivery=False)
        row = self._main(order, self.buffet, 10, chicken=10)
        row.write({"price_unit": 12.00, "price_manual": True})
        row.action_use_menu_price()
        line = order.order_line.filtered(lambda item: item.catering_source == "main")
        self._assert_price_agrees(row, line, 13.99)
        extra = self._extra(order, "FAY-WATER", 1)
        extra.write({"price_unit": 1.00, "price_manual": True})
        extra.action_use_menu_price()
        extra_line = order.order_line.filtered(lambda item: item.catering_extra_id == extra)
        self._assert_price_agrees(extra, extra_line, 1.99)

    def test_zero_price_stays_zero_on_later_saves(self):
        order = self._order(delivery=True)
        row = self._main(order, self.buffet, 10, chicken=10)
        extra = self._extra(order, "FAY-WATER", 2)
        row.write({"price_unit": 0.0, "price_manual": True})
        extra.write({"price_unit": 0.0, "price_manual": True})
        delivery = order.order_line.filtered(lambda item: item.catering_source == "delivery")
        delivery.write({"price_unit": 0.0})
        order.write({"catering_needs_ice": False})
        order.write({"catering_needs_ice": True})
        row.invalidate_recordset()
        extra.invalidate_recordset()
        delivery.invalidate_recordset()
        main_line = order.order_line.filtered(lambda item: item.catering_source == "main")
        extra_line = order.order_line.filtered(lambda item: item.catering_source == "extra")
        self.assertEqual(row.price_unit, 0.0)
        self.assertEqual(main_line.price_unit, 0.0)
        self.assertEqual(extra.price_unit, 0.0)
        self.assertEqual(extra_line.price_unit, 0.0)
        self.assertEqual(delivery.price_unit, 0.0)
        self.assertAlmostEqual(order.amount_untaxed, 0.0, places=2)

    def _legacy_order(self, with_lines):
        order = self.env["sale.order"].with_company(self.company).create(
            {
                "partner_id": self.partner.id,
                "company_id": self.company.id,
                "catering_venue_id": self.venue.id,
                "catering_delivery": False,
            }
        )
        order.with_context(
            skip_catering_price_sync=True, skip_catering_total_refresh=True
        ).write(
            {
                "catering_package_type_id": self.buffet.id,
                "catering_guest_count": 20,
                "catering_chicken_count": 20,
                "catering_cookie_qty": 20,
            }
        )
        if with_lines:
            self.env["sale.order.line"].with_context(skip_catering_price_sync=True).create(
                {
                    "order_id": order.id,
                    "product_id": self.products["FAY-BUFFET"].id,
                    "product_uom_qty": 20,
                    "price_unit": 13.99,
                }
            )
        return order

    def test_migrated_dessert_rows_are_the_only_sheet_source(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "catering_migrate_120",
            "/agent/repos/cateringproject/catering_ops/migrations/18.0.1.12.0/post-migrate.py",
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        order = self._legacy_order(with_lines=True)
        module.migrate(self.env.cr, "18.0.1.11.0")
        cookie = order.catering_extra_ids.filtered(lambda extra: extra.sheet_code == "cookie")
        self.assertEqual(cookie.quantity, 20)
        cookie.unlink()
        order.action_compute_catering_prep()
        self.assertEqual(self._sheet_qty(order, "food", "cookie"), 0)
        module.migrate(self.env.cr, "18.0.1.12.0")
        self.assertFalse(order.catering_extra_ids.filtered(lambda extra: extra.sheet_code == "cookie"))
        copy = order.copy()
        copy.action_compute_catering_prep()
        self.assertEqual(self._sheet_qty(copy, "food", "cookie"), 0)

    def test_migrated_row_price_matches_generated_line(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "catering_migrate_120b",
            "/agent/repos/cateringproject/catering_ops/migrations/18.0.1.12.0/post-migrate.py",
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        order = self._legacy_order(with_lines=False)
        module.migrate(self.env.cr, "18.0.1.11.0")
        row = order.catering_main_ids
        self.assertTrue(order.catering_price_sync)
        order.write({"catering_needs_ice": True})
        line = order.order_line.filtered(lambda item: item.catering_source == "main")
        row.invalidate_recordset()
        self.assertAlmostEqual(row.price_unit, 13.99, places=2)
        self.assertAlmostEqual(line.price_unit, row.price_unit, places=2)
        cookie = order.catering_extra_ids.filtered(lambda extra: extra.sheet_code == "cookie")
        cookie_line = order.order_line.filtered(lambda item: item.catering_extra_id == cookie)
        self.assertAlmostEqual(cookie.price_unit, 1.25, places=2)
        self.assertAlmostEqual(cookie_line.price_unit, cookie.price_unit, places=2)

    def test_invoiced_order_still_saves_kitchen_only_changes(self):
        self.env["account.chart.template"].try_loading(
            "generic_coa", self.company, install_demo=False
        )
        order = self._order(delivery=False)
        self._main(order, self.buffet, 10, chicken=10)
        order.action_confirm()
        order._create_invoices()
        order.write({"catering_pita_cut_style": "grilled", "catering_needs_ice": False})
        self.env["catering.order.extra"].create(
            {
                "order_id": order.id,
                "is_kitchen_note": True,
                "name": "PRACTICE no onion",
                "quantity": 1,
            }
        )
        self.assertEqual(order.catering_pita_cut_style, "grilled")
        self.assertFalse(order.catering_needs_ice)
        self.assertTrue(order.catering_note_ids)
        row = order.catering_main_ids
        with self.assertRaises(UserError):
            row.write({"guest_count": 12, "chicken_count": 12})

    def test_dessert_note_prints_on_food_sheet(self):
        order = self._order(delivery=False)
        self._main(order, self.buffet, 10, chicken=10)
        extra = self._extra(order, "FAY-COOKIE", 10)
        extra.write({"note": "PRACTICE nut allergy"})
        order.action_compute_catering_prep()
        names = " ".join(order.catering_food_sheet_id.line_ids.mapped("name"))
        self.assertIn("PRACTICE nut allergy", names)

    def test_unpriced_and_held_prices_show_both_notices(self):
        order = self._order(delivery=False)
        self._main(order, self.buffet, 10, chicken=10)
        self.env["catering.order.extra"].create(
            {
                "order_id": order.id,
                "name": "PRACTICE free text platter",
                "quantity": 1,
            }
        )
        order.with_context(skip_catering_price_sync=True).write({"catering_price_sync": False})
        order.invalidate_recordset(["catering_price_notice"])
        notice = order.catering_price_notice or ""
        self.assertIn("No price", notice)
        self.assertIn("Build prices from Catering tab", notice)

    def test_extra_uses_kitchen_unit_not_odoo_units(self):
        order = self._order(delivery=False)
        extra = self._extra(order, "FAY-TEA-SWEET", 1)
        self.assertEqual(extra.uom_name, "gallon")
        self.assertNotEqual(self.products["FAY-TEA-SWEET"].uom_id.name, "gallon")
        order.action_compute_catering_prep()
        tea = order.catering_food_sheet_id.line_ids.filtered(
            lambda line: line.item_code == "sweet_tea"
        )
        self.assertEqual(tea.uom_name, "gallon")

    def test_pita_bar_premium_meat_warns_without_inventing_food(self):
        order = self._order(delivery=False)
        self._main(order, self.byop, 4, chicken=2, steak=2)
        self.assertIn(
            "No kitchen amount is set for steak on Build Your Own Pita Bar",
            order.catering_kitchen_warning or "",
        )
        order.action_compute_catering_prep()
        self.assertIn(
            "No kitchen amount is set for steak on Build Your Own Pita Bar",
            order.catering_food_sheet_id.header_warning or "",
        )
        self.assertEqual(self._sheet_qty(order, "food", "steak_skewer"), 0)
        premium = order.order_line.filtered(lambda line: line.catering_source == "premium")
        self.assertEqual(premium.product_uom_qty, 2)

    def test_paid_total_mismatch_is_a_notice_only(self):
        order = self._order(delivery=False)
        row = self._main(order, self.buffet, 10, chicken=10)
        self.env["catering.payment"].create(
            {
                "order_id": order.id,
                "amount": order.amount_total,
                "status": "paid",
            }
        )
        order.catering_paid = True
        row.write({"guest_count": 12, "chicken_count": 12})
        order.invalidate_recordset(["catering_paid_warning"])
        warning = order.catering_paid_warning or ""
        self.assertIn("amount paid", warning)
        self.assertIn("%.2f" % order.amount_total, warning)
        self.assertTrue(order.catering_paid)
