from odoo import api, fields, models
from odoo.exceptions import ValidationError


class CateringOrderExtra(models.Model):
    _name = "catering.order.extra"
    _description = "Catering order extra"
    _order = "sequence, id"

    sequence = fields.Integer(default=10)
    order_id = fields.Many2one(
        "sale.order", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        "res.company",
        related="order_id.company_id",
        store=True,
        index=True,
    )
    currency_id = fields.Many2one(related="order_id.currency_id")
    product_id = fields.Many2one(
        "product.product",
        string="Menu item",
        check_company=True,
        domain="[('sale_ok', '=', True), ('catering_role', 'in', ['extra', 'dessert', 'tea_sweet', 'tea_unsweet']), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )
    name = fields.Char(string="Item")
    quantity = fields.Float(default=1.0)
    uom_name = fields.Char(string="Unit")
    note = fields.Char(string="Note")
    is_kitchen_note = fields.Boolean(string="Kitchen note", default=False)
    sheet_code = fields.Selection(
        [
            ("cookie", "Chocolate chip cookie"),
            ("baklava", "Baklava"),
            ("mini_baklava", "Mini baklava"),
            ("dessert_triangle", "Dessert triangles"),
            ("sweet_tea", "Sweet tea"),
            ("unsweet_tea", "Unsweet tea"),
        ],
        string="Sheet item",
    )
    price_unit = fields.Float(string="Unit price", digits="Product Price")
    price_manual = fields.Boolean(default=False, copy=True)
    price_subtotal = fields.Monetary(
        string="Subtotal", compute="_compute_price_subtotal", currency_field="currency_id"
    )

    @api.constrains("name", "product_id", "is_kitchen_note", "note")
    def _check_extra_name(self):
        for extra in self:
            if extra.product_id or extra.is_kitchen_note:
                if extra.is_kitchen_note and not (extra.name or extra.note):
                    raise ValidationError("A kitchen note needs the note text.")
                continue
            if not extra.name:
                raise ValidationError("An extra needs a menu item or a name.")

    @api.depends("quantity", "price_unit", "is_kitchen_note", "product_id")
    def _compute_price_subtotal(self):
        for extra in self:
            if extra.is_kitchen_note or not extra.product_id:
                extra.price_subtotal = 0.0
            else:
                extra.price_subtotal = (extra.quantity or 0.0) * (extra.price_unit or 0.0)

    @api.onchange("product_id")
    def _onchange_product_id(self):
        for extra in self:
            product = extra.product_id
            if not product:
                continue
            extra.is_kitchen_note = False
            extra.name = product.name
            extra.uom_name = product.catering_kitchen_unit or product.uom_id.name or ""
            extra.sheet_code = product.catering_sheet_code or False
            if not extra.quantity:
                extra.quantity = 1.0
            if not extra.price_manual:
                extra.price_unit = product.lst_price

    @api.onchange("price_unit")
    def _onchange_price_unit(self):
        for extra in self:
            if not extra.product_id:
                extra.price_manual = False
                continue
            extra.price_manual = abs(
                (extra.price_unit or 0.0) - (extra.product_id.lst_price or 0.0)
            ) > 0.0001
            if (extra.price_unit or 0.0) == 0.0:
                extra.price_manual = True

    def action_use_menu_price(self):
        for extra in self:
            if not extra.product_id:
                continue
            extra.write(
                {"price_unit": extra.product_id.lst_price, "price_manual": False}
            )
        return True

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            product = (
                self.env["product.product"].browse(vals["product_id"])
                if vals.get("product_id")
                else False
            )
            if product:
                vals.setdefault("name", product.name)
                vals.setdefault(
                    "uom_name",
                    product.catering_kitchen_unit or product.uom_id.name or "",
                )
                if "price_unit" in vals and not vals.get("price_unit") and "price_manual" not in vals:
                    vals["price_manual"] = True
                vals.setdefault("sheet_code", product.catering_sheet_code or False)
                vals.setdefault("quantity", 1.0)
                if "price_unit" not in vals:
                    vals["price_unit"] = product.lst_price
            if vals.get("is_kitchen_note") and not vals.get("name"):
                vals["name"] = vals.get("note") or "Kitchen note"
        extras = super().create(vals_list)
        extras.mapped("order_id")._catering_after_extras_changed()
        return extras

    def write(self, vals):
        res = super().write(vals)
        if self.env.context.get("skip_catering_price_sync"):
            return res
        if "price_unit" in vals:
            lines = self.env["sale.order.line"].search(
                [("catering_extra_id", "in", self.ids), ("catering_generated", "=", True)]
            )
            lines.with_context(skip_catering_price_sync=True).write(
                {"catering_keep_price": False}
            )
        if "product_id" in vals:
            for extra in self:
                if extra.product_id and not extra.is_kitchen_note:
                    fill = {}
                    if not extra.name:
                        fill["name"] = extra.product_id.name
                    if not extra.uom_name:
                        fill["uom_name"] = extra.product_id.uom_id.name or ""
                    fill["sheet_code"] = extra.product_id.catering_sheet_code or False
                    if fill:
                        extra.with_context(skip_catering_price_sync=True).write(fill)
        self.mapped("order_id")._catering_after_extras_changed()
        return res

    def unlink(self):
        orders = self.mapped("order_id")
        res = super().unlink()
        orders._catering_after_extras_changed()
        return res
