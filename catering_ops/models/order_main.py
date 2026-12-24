from odoo import api, fields, models
from odoo.exceptions import ValidationError


class CateringOrderMain(models.Model):
    _name = "catering.order.main"
    _description = "Catering order main option"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    order_id = fields.Many2one(
        "sale.order", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        "res.company", related="order_id.company_id", store=True, index=True
    )
    currency_id = fields.Many2one(related="order_id.currency_id")
    package_type_id = fields.Many2one(
        "catering.package.type", string="Package", required=True
    )
    guest_count = fields.Integer(string="Guests", default=0)
    chicken_count = fields.Integer(string="Chicken")
    gyro_count = fields.Integer(string="Gyro")
    falafel_count = fields.Integer(string="Falafel")
    steak_count = fields.Integer(string="Steak")
    salmon_count = fields.Integer(string="Salmon")
    lamb_count = fields.Integer(string="Lamb")
    hummus_qty = fields.Integer(string="Hummus for (people)", default=0)
    platter_total = fields.Integer(
        string="Platter total", compute="_compute_platter"
    )
    platter_status = fields.Char(string="Platter check", compute="_compute_platter")
    price_unit = fields.Float(string="Unit price", digits="Product Price")
    price_manual = fields.Boolean(default=False, copy=True)
    price_subtotal = fields.Monetary(
        string="Subtotal", compute="_compute_price_subtotal", currency_field="currency_id"
    )

    @api.depends(
        "guest_count",
        "chicken_count",
        "gyro_count",
        "falafel_count",
        "steak_count",
        "salmon_count",
        "lamb_count",
    )
    def _compute_platter(self):
        for row in self:
            total = row._platter_guest_total()
            guests = row.guest_count or 0
            row.platter_total = total
            if guests <= 0:
                row.platter_status = "Set guests"
            elif total == guests:
                row.platter_status = "OK"
            else:
                row.platter_status = "MISMATCH — %s must equal %s" % (total, guests)

    @api.depends("guest_count", "price_unit")
    def _compute_price_subtotal(self):
        for row in self:
            row.price_subtotal = (row.guest_count or 0) * (row.price_unit or 0.0)

    def _platter_guest_total(self):
        self.ensure_one()
        return (
            (self.chicken_count or 0)
            + (self.gyro_count or 0)
            + (self.falafel_count or 0)
            + (self.steak_count or 0)
            + (self.salmon_count or 0)
            + (self.lamb_count or 0)
        )

    def _premium_guest_total(self):
        self.ensure_one()
        return (
            (self.steak_count or 0)
            + (self.salmon_count or 0)
            + (self.lamb_count or 0)
        )

    @api.constrains("hummus_qty", "guest_count")
    def _check_hummus_qty(self):
        for row in self:
            hummus = row.hummus_qty or 0
            guests = row.guest_count or 0
            if hummus < 0:
                raise ValidationError(
                    "Hummus for (people) cannot be negative on %s."
                    % (row.package_type_id.name or "a main option")
                )
            if hummus > guests:
                raise ValidationError(
                    "Hummus for (people) cannot be more than guests on %s. "
                    "Guests: %s. Hummus: %s."
                    % (row.package_type_id.name or "a main option", guests, hummus)
                )

    @api.onchange("package_type_id")
    def _onchange_package_type_id(self):
        for row in self:
            product = row.order_id._catering_product_for_package(row.package_type_id)
            if product and not row.price_manual:
                row.price_unit = product.lst_price

    @api.onchange("price_unit")
    def _onchange_price_unit(self):
        for row in self:
            product = row.order_id._catering_product_for_package(row.package_type_id)
            menu = product.lst_price if product else 0.0
            row.price_manual = bool(product) and abs((row.price_unit or 0.0) - menu) > 0.0001
            if (row.price_unit or 0.0) == 0.0:
                row.price_manual = True

    def action_use_menu_price(self):
        for row in self:
            product = row.order_id._catering_product_for_package(row.package_type_id)
            if not product:
                continue
            row.write({"price_unit": product.lst_price, "price_manual": False})
        return True

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("package_type_id") and "price_unit" not in vals:
                order = self.env["sale.order"].browse(vals.get("order_id"))
                package = self.env["catering.package.type"].browse(vals["package_type_id"])
                product = order._catering_product_for_package(package) if order else False
                if product:
                    vals["price_unit"] = product.lst_price
        rows = super().create(vals_list)
        rows.mapped("order_id")._catering_after_mains_changed()
        return rows

    def write(self, vals):
        res = super().write(vals)
        if self.env.context.get("skip_catering_price_sync"):
            return res
        if "price_unit" in vals:
            lines = self.env["sale.order.line"].search(
                [("catering_main_id", "in", self.ids), ("catering_generated", "=", True)]
            )
            lines.with_context(skip_catering_price_sync=True).write(
                {"catering_keep_price": False}
            )
        self.mapped("order_id")._catering_after_mains_changed()
        return res

    def unlink(self):
        orders = self.mapped("order_id")
        res = super().unlink()
        orders._catering_after_mains_changed()
        return res
