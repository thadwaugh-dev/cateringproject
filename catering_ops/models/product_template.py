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
