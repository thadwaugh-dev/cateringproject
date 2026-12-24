from odoo import api, fields, models

from ..product_roles import EXTRA_ROLES


class ProductTemplate(models.Model):
    _inherit = "product.template"

    catering_role = fields.Selection(
        [
            ("main", "Main package"),
            ("extra", "Extra / add-on"),
            ("dessert", "Dessert"),
            ("tea_sweet", "Sweet tea"),
            ("tea_unsweet", "Unsweet tea"),
            ("hummus_addon", "Hummus add-on"),
            ("premium_meat", "Premium meat"),
            ("packaging", "Individual packaging"),
            ("delivery", "Delivery"),
        ],
        string="Catering role",
        index=True,
        copy=False,
    )
    catering_package_type_id = fields.Many2one(
        "catering.package.type",
        string="Catering package",
        copy=False,
    )
    catering_sheet_code = fields.Selection(
        [
            ("cookie", "Chocolate chip cookie"),
            ("baklava", "Baklava"),
            ("mini_baklava", "Mini baklava"),
            ("dessert_triangle", "Dessert triangles"),
            ("sweet_tea", "Sweet tea"),
            ("unsweet_tea", "Unsweet tea"),
        ],
        string="Catering sheet item",
        copy=False,
    )
    catering_kitchen_unit = fields.Char(
        string="Catering kitchen unit",
        copy=False,
        help="Printed on kitchen sheets. Does not change the product unit of measure.",
    )
    catering_menu_sequence = fields.Integer(
        string="Catering menu order",
        default=100,
        copy=False,
    )


class ProductProduct(models.Model):
    _inherit = "product.product"

    catering_role = fields.Selection(
        related="product_tmpl_id.catering_role", store=True, index=True
    )
    catering_package_type_id = fields.Many2one(
        related="product_tmpl_id.catering_package_type_id", store=True
    )
    catering_sheet_code = fields.Selection(
        related="product_tmpl_id.catering_sheet_code", store=True
    )
    catering_kitchen_unit = fields.Char(
        related="product_tmpl_id.catering_kitchen_unit", store=True
    )
    catering_menu_sequence = fields.Integer(
        related="product_tmpl_id.catering_menu_sequence", store=True
    )

    @api.model
    def name_search(self, name="", args=None, operator="ilike", limit=100):
        result = super().name_search(name=name, args=args, operator=operator, limit=limit)
        if not self.env.context.get("catering_menu_choice") or not result:
            return result
        products = self.browse([row[0] for row in result])
        order = {
            product.id: (product.catering_menu_sequence or 100, product.name or "")
            for product in products
        }
        return sorted(result, key=lambda row: order.get(row[0], (100, row[1])))

    @api.depends_context(
        "display_default_code",
        "seller_id",
        "company_id",
        "partner_id",
        "lang",
        "catering_menu_choice",
    )
    def _compute_display_name(self):
        super()._compute_display_name()
        if not self.env.context.get("catering_menu_choice"):
            return
        for product in self:
            price = product.lst_price or 0.0
            label = product.name or product.display_name
            product.display_name = "%s — $%.2f" % (label, price)

    def _catering_is_extra_choice(self):
        self.ensure_one()
        return self.catering_role in EXTRA_ROLES
