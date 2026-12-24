from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    catering_generated = fields.Boolean(copy=True, default=False, index=True)
    catering_source = fields.Selection(
        [
            ("main", "Main"),
            ("extra", "Extra"),
            ("hummus", "Hummus add-on"),
            ("premium", "Premium meat"),
            ("packaging", "Individual packaging"),
            ("delivery", "Delivery"),
        ],
        copy=True,
    )
    catering_main_id = fields.Many2one(
        "catering.order.main", copy=False, ondelete="set null", index=True
    )
    catering_extra_id = fields.Many2one(
        "catering.order.extra", copy=False, ondelete="set null", index=True
    )
    catering_keep_price = fields.Boolean(copy=True, default=False)
    catering_keep_discount = fields.Boolean(copy=True, default=False)
    catering_keep_tax = fields.Boolean(copy=True, default=False)
    catering_menu_price = fields.Float(copy=True, digits="Product Price")

    def action_catering_use_menu_price(self):
        for line in self:
            if not line.catering_generated:
                continue
            price = line.catering_menu_price
            if line.catering_source == "main" and line.catering_main_id:
                product = line.order_id._catering_product_for_package(
                    line.catering_main_id.package_type_id
                )
                price = product.lst_price if product else price
                line.catering_main_id.with_context(skip_catering_price_sync=True).write(
                    {"price_unit": price, "price_manual": False}
                )
            elif line.catering_source == "extra" and line.catering_extra_id:
                product = line.catering_extra_id.product_id
                price = product.lst_price if product else price
                line.catering_extra_id.with_context(skip_catering_price_sync=True).write(
                    {"price_unit": price, "price_manual": False}
                )
            elif line.product_id:
                price = line.product_id.lst_price
            line.with_context(skip_catering_price_sync=True).write(
                {
                    "price_unit": price,
                    "catering_keep_price": False,
                    "catering_menu_price": price,
                }
            )
        return True

    def write(self, vals):
        res = super().write(vals)
        if self.env.context.get("skip_catering_price_sync"):
            return res
        tracked = {"price_unit", "discount", "tax_id"}
        if not tracked.intersection(vals):
            return res
        for line in self.filtered("catering_generated"):
            updates = {}
            if "price_unit" in vals:
                updates["catering_keep_price"] = True
                if line.catering_source == "main" and line.catering_main_id:
                    line.catering_main_id.with_context(
                        skip_catering_price_sync=True
                    ).write({"price_unit": line.price_unit, "price_manual": True})
                elif line.catering_source == "extra" and line.catering_extra_id:
                    line.catering_extra_id.with_context(
                        skip_catering_price_sync=True
                    ).write({"price_unit": line.price_unit, "price_manual": True})
                elif line.catering_source == "delivery":
                    line.order_id.with_context(skip_catering_price_sync=True).write(
                        {
                            "catering_delivery_unit_price": line.price_unit,
                            "catering_delivery_price_manual": True,
                        }
                    )
                elif line.catering_source == "hummus":
                    line.order_id.with_context(skip_catering_price_sync=True).write(
                        {
                            "catering_hummus_unit_price": line.price_unit,
                            "catering_hummus_price_manual": True,
                        }
                    )
                elif line.catering_source == "premium":
                    line.order_id.with_context(skip_catering_price_sync=True).write(
                        {
                            "catering_premium_unit_price": line.price_unit,
                            "catering_premium_price_manual": True,
                        }
                    )
                elif line.catering_source == "packaging":
                    line.order_id.with_context(skip_catering_price_sync=True).write(
                        {
                            "catering_packaging_unit_price": line.price_unit,
                            "catering_packaging_price_manual": True,
                        }
                    )
            if "discount" in vals:
                updates["catering_keep_discount"] = True
            if "tax_id" in vals:
                updates["catering_keep_tax"] = True
            if updates:
                line.with_context(skip_catering_price_sync=True).write(updates)
        return res
