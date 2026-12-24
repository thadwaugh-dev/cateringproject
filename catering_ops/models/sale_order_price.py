from odoo import api, fields, models
from odoo.exceptions import UserError


CHARGE_SOURCES = ("hummus", "premium", "packaging", "delivery")


class SaleOrderPrice(models.Model):
    _inherit = "sale.order"

    catering_price_sync = fields.Boolean(
        string="Build prices from Catering tab",
        default=True,
        copy=True,
        help="When on, saving the Catering tab writes the matching Order Lines.",
    )
    catering_price_notice = fields.Text(
        string="Price notice", compute="_compute_catering_price_notice"
    )
    catering_amount_untaxed = fields.Monetary(
        related="amount_untaxed", string="Untaxed amount"
    )
    catering_amount_tax = fields.Monetary(related="amount_tax", string="Tax")
    catering_amount_total = fields.Monetary(related="amount_total", string="Order total")
    catering_hummus_unit_price = fields.Float(copy=True, digits="Product Price")
    catering_premium_unit_price = fields.Float(copy=True, digits="Product Price")
    catering_packaging_unit_price = fields.Float(copy=True, digits="Product Price")
    catering_delivery_unit_price = fields.Float(copy=True, digits="Product Price")
    catering_hummus_price_manual = fields.Boolean(copy=True, default=False)
    catering_premium_price_manual = fields.Boolean(copy=True, default=False)
    catering_packaging_price_manual = fields.Boolean(copy=True, default=False)
    catering_delivery_price_manual = fields.Boolean(copy=True, default=False)

    def _compute_catering_price_notice(self):
        for order in self:
            order.catering_price_notice = order._catering_missing_price_text()

    def _catering_product_by_role(self, role):
        self.ensure_one()
        return self.env["product.product"].search(
            [
                ("catering_role", "=", role),
                ("sale_ok", "=", True),
                ("company_id", "=", self.company_id.id),
            ],
            limit=1,
        )

    def _catering_product_for_package(self, package):
        self.ensure_one()
        if not package:
            return self.env["product.product"]
        return self.env["product.product"].search(
            [
                ("catering_role", "=", "main"),
                ("catering_package_type_id", "=", package.id),
                ("sale_ok", "=", True),
                ("company_id", "=", self.company_id.id),
            ],
            limit=1,
        )

    def _catering_missing_price_text(self):
        self.ensure_one()
        missing = []
        for row in self.catering_main_ids:
            if row.package_type_id and not self._catering_product_for_package(
                row.package_type_id
            ):
                missing.append(row.package_type_id.name or "Main option")
        hummus_people = sum(self.catering_main_ids.mapped("hummus_qty"))
        if hummus_people and not self._catering_product_by_role("hummus_addon"):
            missing.append("Hummus add-on")
        premium = sum(row._premium_guest_total() for row in self.catering_main_ids)
        if premium and not self._catering_product_by_role("premium_meat"):
            missing.append("Premium meat")
        if self.catering_packaging and not self._catering_product_by_role("packaging"):
            missing.append("Individual packaging")
        if self.catering_delivery and not self._catering_product_by_role("delivery"):
            missing.append("Delivery")
        for extra in self.catering_extra_ids:
            if extra.is_kitchen_note:
                continue
            if extra.product_id:
                continue
            if extra.sheet_code or (extra.name and extra.quantity):
                # Named extras without a product cannot be priced.
                if extra.name:
                    missing.append(extra.name)
        parts = []
        if missing:
            company = self.company_id.name or "this company"
            parts.append(
                "No price in %s for: %s. The order was saved and the sheets can still be computed."
                % (company, ", ".join(missing))
            )
        if not self.catering_price_sync and self._catering_has_content():
            parts.append(
                "This order already had Order Lines. "
                "Click Build prices from Catering tab to connect them. "
                "Existing lines and totals were left as they are."
            )
        return "\n".join(parts) if parts else False

    def _catering_has_content(self):
        self.ensure_one()
        return bool(
            self.catering_main_ids
            or self.catering_extra_ids
            or self.catering_packaging
            or self.catering_delivery
        )

    def _catering_price_block_reason(self):
        self.ensure_one()
        if self.state == "cancel":
            return "This order is cancelled. Catering prices were not changed."
        if self.locked:
            return "This order is locked. Unlock it before changing catering prices."
        invoiced = self.order_line.filtered(
            lambda line: line.catering_generated and line.qty_invoiced
        )
        if invoiced:
            return "This order already has an invoice. Catering prices were not changed."
        return False

    def _catering_guard_price_edit(self):
        self.ensure_one()
        reason = self._catering_price_block_reason()
        if reason:
            raise UserError(reason)

    def _catering_priced_lines_would_change(self):
        self.ensure_one()
        wanted = {item["key"]: item for item in self._catering_wanted_lines()}
        existing = {}
        for line in self.order_line.filtered("catering_generated"):
            key = self._catering_line_key(line)
            if key:
                existing[key] = line
        if set(wanted) != set(existing):
            return True
        for key, item in wanted.items():
            line = existing[key]
            if line.product_id != item["product"]:
                return True
            if abs((line.product_uom_qty or 0.0) - item["qty"]) > 0.0001:
                return True
            if not line.catering_keep_price and abs((line.price_unit or 0.0) - item["price"]) > 0.0001:
                return True
        return False

    def _catering_wanted_lines(self):
        """Return the generated lines this order should have, in print order."""
        self.ensure_one()
        wanted = []
        seq = 10
        for row in self.catering_main_ids:
            product = self._catering_product_for_package(row.package_type_id)
            if not product or not (row.guest_count or 0):
                continue
            price = row.price_unit or 0.0
            if not row.price_manual and not price:
                price = product.lst_price
                row.with_context(skip_catering_price_sync=True).write(
                    {"price_unit": price}
                )
            wanted.append(
                {
                    "key": ("main", row.id),
                    "source": "main",
                    "main": row,
                    "extra": False,
                    "product": product,
                    "qty": float(row.guest_count or 0),
                    "price": price,
                    "menu_price": product.lst_price,
                    "name": product.name,
                    "sequence": seq,
                }
            )
            seq += 1
        hummus_people = sum(self.catering_main_ids.mapped("hummus_qty"))
        hummus_product = self._catering_product_by_role("hummus_addon")
        if hummus_people and hummus_product:
            price = (
                self.catering_hummus_unit_price
                if self.catering_hummus_price_manual
                else (self.catering_hummus_unit_price or hummus_product.lst_price)
            )
            wanted.append(
                {
                    "key": ("hummus", 0),
                    "source": "hummus",
                    "main": False,
                    "extra": False,
                    "product": hummus_product,
                    "qty": float(hummus_people),
                    "price": price,
                    "menu_price": hummus_product.lst_price,
                    "name": hummus_product.name,
                    "sequence": seq,
                }
            )
            seq += 1
        premium = sum(row._premium_guest_total() for row in self.catering_main_ids)
        premium_product = self._catering_product_by_role("premium_meat")
        if premium and premium_product:
            price = (
                self.catering_premium_unit_price
                if self.catering_premium_price_manual
                else (self.catering_premium_unit_price or premium_product.lst_price)
            )
            wanted.append(
                {
                    "key": ("premium", 0),
                    "source": "premium",
                    "main": False,
                    "extra": False,
                    "product": premium_product,
                    "qty": float(premium),
                    "price": price,
                    "menu_price": premium_product.lst_price,
                    "name": premium_product.name,
                    "sequence": seq,
                }
            )
            seq += 1
        pack_product = self._catering_product_by_role("packaging")
        pack_qty = self.catering_packaging_qty or 0
        if self.catering_packaging and pack_qty and pack_product:
            price = (
                self.catering_packaging_unit_price
                if self.catering_packaging_price_manual
                else (self.catering_packaging_unit_price or pack_product.lst_price)
            )
            wanted.append(
                {
                    "key": ("packaging", 0),
                    "source": "packaging",
                    "main": False,
                    "extra": False,
                    "product": pack_product,
                    "qty": float(pack_qty),
                    "price": price,
                    "menu_price": pack_product.lst_price,
                    "name": pack_product.name,
                    "sequence": seq,
                }
            )
            seq += 1
        for extra in self.catering_extra_ids:
            if extra.is_kitchen_note or not extra.product_id:
                continue
            if extra.product_id.company_id and extra.product_id.company_id != self.company_id:
                continue
            qty = extra.quantity or 0.0
            if qty <= 0:
                continue
            price = extra.price_unit or 0.0
            if not extra.price_manual and not price:
                price = extra.product_id.lst_price
                extra.with_context(skip_catering_price_sync=True).write(
                    {"price_unit": price}
                )
            wanted.append(
                {
                    "key": ("extra", extra.id),
                    "source": "extra",
                    "main": False,
                    "extra": extra,
                    "product": extra.product_id,
                    "qty": qty,
                    "price": price,
                    "menu_price": extra.product_id.lst_price,
                    "name": extra.name or extra.product_id.name,
                    "sequence": seq,
                }
            )
            seq += 1
        delivery_product = self._catering_product_by_role("delivery")
        if self.catering_delivery and delivery_product:
            price = (
                self.catering_delivery_unit_price
                if self.catering_delivery_price_manual
                else (self.catering_delivery_unit_price or delivery_product.lst_price)
            )
            wanted.append(
                {
                    "key": ("delivery", 0),
                    "source": "delivery",
                    "main": False,
                    "extra": False,
                    "product": delivery_product,
                    "qty": 1.0,
                    "price": price,
                    "menu_price": delivery_product.lst_price,
                    "name": delivery_product.name,
                    "sequence": seq,
                }
            )
        return wanted

    def _catering_line_key(self, line):
        if line.catering_source == "main" and line.catering_main_id:
            return ("main", line.catering_main_id.id)
        if line.catering_source == "extra" and line.catering_extra_id:
            return ("extra", line.catering_extra_id.id)
        if line.catering_source in CHARGE_SOURCES:
            return (line.catering_source, 0)
        return None

    def _catering_store_charge_prices(self, wanted):
        self.ensure_one()
        vals = {}
        for item in wanted:
            if (
                item["source"] == "hummus"
                and not self.catering_hummus_price_manual
                and not self.catering_hummus_unit_price
            ):
                vals["catering_hummus_unit_price"] = item["price"]
            elif (
                item["source"] == "premium"
                and not self.catering_premium_price_manual
                and not self.catering_premium_unit_price
            ):
                vals["catering_premium_unit_price"] = item["price"]
            elif (
                item["source"] == "packaging"
                and not self.catering_packaging_price_manual
                and not self.catering_packaging_unit_price
            ):
                vals["catering_packaging_unit_price"] = item["price"]
            elif (
                item["source"] == "delivery"
                and not self.catering_delivery_price_manual
                and not self.catering_delivery_unit_price
            ):
                vals["catering_delivery_unit_price"] = item["price"]
        if vals:
            self.with_context(skip_catering_price_sync=True).write(vals)

    def _catering_sync_price_lines(self):
        if self.env.context.get("skip_catering_price_sync"):
            return
        for order in self:
            if not order.catering_price_sync:
                continue
            if not order.id:
                continue
            if order._catering_price_block_reason():
                if order._catering_priced_lines_would_change():
                    order._catering_guard_price_edit()
                continue
            wanted = order._catering_wanted_lines()
            order._catering_store_charge_prices(wanted)
            existing = {}
            for line in order.order_line.filtered("catering_generated"):
                key = order._catering_line_key(line)
                if key:
                    existing[key] = line
            Line = self.env["sale.order.line"].with_context(
                skip_catering_price_sync=True
            )
            keep_ids = set()
            for item in wanted:
                line = existing.get(item["key"])
                if line:
                    keep_ids.add(line.id)
                    updates = {
                        "product_uom_qty": item["qty"],
                        "sequence": item["sequence"],
                        "catering_menu_price": item["menu_price"],
                    }
                    if line.product_id != item["product"]:
                        updates["product_id"] = item["product"].id
                    # The Catering tab is the source unless Order Lines was the last edit
                    # and the row still shows that same price.
                    if abs((line.price_unit or 0.0) - item["price"]) > 0.0001:
                        updates["price_unit"] = item["price"]
                        updates["catering_keep_price"] = False
                    line.write(updates)
                    # Pin the saved price. Odoo otherwise recomputes from the
                    # current product price on the next order save.
                    pinned = line.price_unit
                    line.with_context(skip_catering_price_sync=True).write(
                        {
                            "price_unit": pinned,
                            "technical_price_unit": 0.0 if pinned else 1.0,
                        }
                    )
                    if "product_id" in updates and not line.catering_keep_tax:
                        line._compute_tax_id()
                else:
                    created = Line.create(
                        {
                            "order_id": order.id,
                            "product_id": item["product"].id,
                            "product_uom_qty": item["qty"],
                            "price_unit": item["price"],
                            "name": item["name"],
                            "sequence": item["sequence"],
                            "catering_generated": True,
                            "catering_source": item["source"],
                            "catering_main_id": item["main"].id if item["main"] else False,
                            "catering_extra_id": item["extra"].id if item["extra"] else False,
                            "catering_menu_price": item["menu_price"],
                            "catering_keep_price": bool(
                                (item["main"] and item["main"].price_manual)
                                or (item["extra"] and item["extra"].price_manual)
                            ),
                        }
                    )
                    # Keep the Catering-tab price. Odoo would otherwise replace it
                    # with the current product price.
                    created.with_context(skip_catering_price_sync=True).write(
                        {
                            "price_unit": item["price"],
                            "technical_price_unit": 0.0 if item["price"] else 1.0,
                        }
                    )
                    keep_ids.add(created.id)
            stale = order.order_line.filtered(
                lambda line: line.catering_generated and line.id not in keep_ids
            )
            if stale:
                stale.with_context(skip_catering_price_sync=True).unlink()

    def action_catering_build_prices(self):
        """Adopt existing lines for the same product, then keep them in sync."""
        for order in self:
            order._catering_guard_price_edit()
            wanted = order._catering_wanted_lines()
            used = set()
            for item in wanted:
                already = order.order_line.filtered(
                    lambda line, item=item: line.catering_generated
                    and order._catering_line_key(line) == item["key"]
                )
                if already:
                    used.update(already.ids)
                    continue
                match = order.order_line.filtered(
                    lambda line, item=item: not line.catering_generated
                    and not line.display_type
                    and line.product_id == item["product"]
                    and line.id not in used
                )[:1]
                if match:
                    match.with_context(skip_catering_price_sync=True).write(
                        {
                            "catering_generated": True,
                            "catering_source": item["source"],
                            "catering_main_id": item["main"].id if item["main"] else False,
                            "catering_extra_id": item["extra"].id if item["extra"] else False,
                            "catering_menu_price": item["menu_price"],
                            "catering_keep_price": True,
                            "catering_keep_discount": True,
                            "catering_keep_tax": True,
                        }
                    )
                    used.add(match.id)
            order.with_context(skip_catering_price_sync=True).write(
                {"catering_price_sync": True}
            )
            order._catering_sync_price_lines()
        return True

    def action_catering_use_menu_prices(self):
        for order in self:
            order._catering_guard_price_edit()
            for row in order.catering_main_ids:
                row.action_use_menu_price()
            for extra in order.catering_extra_ids:
                extra.action_use_menu_price()
            resets = {}
            for role, field_name in (
                ("hummus_addon", "catering_hummus_unit_price"),
                ("premium_meat", "catering_premium_unit_price"),
                ("packaging", "catering_packaging_unit_price"),
                ("delivery", "catering_delivery_unit_price"),
            ):
                product = order._catering_product_by_role(role)
                if product:
                    resets[field_name] = product.lst_price
            if resets:
                order.with_context(skip_catering_price_sync=True).write(resets)
            generated = order.order_line.filtered("catering_generated")
            generated.with_context(skip_catering_price_sync=True).write(
                {
                    "catering_keep_price": False,
                    "catering_keep_discount": False,
                    "catering_keep_tax": False,
                    "discount": 0.0,
                }
            )
            for line in generated:
                if line.product_id:
                    price = line.product_id.lst_price
                    line.with_context(skip_catering_price_sync=True).write(
                        {
                            "price_unit": price,
                            "technical_price_unit": 0.0 if price else 1.0,
                            "catering_menu_price": price,
                        }
                    )
                    line._compute_tax_id()
            order._catering_sync_price_lines()
        return True
