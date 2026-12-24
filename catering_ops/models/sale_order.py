from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..product_roles import SHEET_DESSERT_CODES, SHEET_TEA_CODES
from ..qty_engine import (
    append_order_extras,
    build_opt_in_extras,
    build_service_lines,
    combine_prep_lines,
    compute_prep_lines,
    enrich_lines,
    lines_for_sheet,
    paper_goods_lines,
)

CATERING_WRITE_FIELDS = {
    "catering_main_ids",
    "catering_extra_ids",
    "catering_note_ids",
    "catering_packaging",
    "catering_packaging_qty",
    "catering_delivery",
    "catering_pita_cut_style",
    "catering_pita_grilled",
    "catering_pita_fried",
    "catering_needs_ice",
}


class SaleOrder(models.Model):
    _inherit = "sale.order"

    catering_package_type_id = fields.Many2one(
        "catering.package.type",
        string="Package",
        help="First main option. Kept so older screens and receipts still have a package.",
    )
    catering_venue_id = fields.Many2one(
        "catering.venue",
        string="Venue",
        index=True,
        tracking=True,
        check_company=True,
        help="Delivery destination. Choose any venue in this company. Preferred venues on the customer are a shortcut, not a limit.",
    )
    catering_preferred_venue_ids = fields.Many2many(
        related="partner_id.catering_preferred_venue_ids",
        string="Preferred venues",
        readonly=True,
        groups="sales_team.group_sale_salesman",
    )
    catering_main_ids = fields.One2many(
        "catering.order.main",
        "order_id",
        string="Main options",
        copy=True,
    )
    catering_guest_count = fields.Integer(
        string="Guest count",
        help="Sum of guests on the main options.",
    )
    catering_chicken_count = fields.Integer(string="Chicken guests")
    catering_gyro_count = fields.Integer(string="Gyro guests")
    catering_falafel_count = fields.Integer(string="Falafel guests")
    catering_steak_count = fields.Integer(string="Steak guests")
    catering_salmon_count = fields.Integer(string="Salmon guests")
    catering_lamb_count = fields.Integer(string="Lamb guests")
    catering_platter_total = fields.Integer(
        string="Platter total",
        compute="_compute_catering_platter_total",
        help="Sum of chicken + gyro + falafel + steak + salmon + lamb. Must equal Guest count.",
    )
    catering_platter_status = fields.Char(
        string="Platter check",
        compute="_compute_catering_platter_total",
    )
    catering_hummus = fields.Boolean(string="Hummus add-on")
    catering_hummus_qty = fields.Integer(
        string="Hummus for (people)",
        default=0,
        help="People the hummus add-on covers. Hummus lb and hummus pita add-on scale from this, not guest count.",
    )
    catering_needs_ice = fields.Boolean(string="Needs ice", default=True)
    catering_dessert = fields.Selection(
        [
            ("none", "None"),
            ("cookie", "Chocolate chip cookie"),
        ],
        string="Dessert (legacy)",
        default="none",
    )
    catering_sweet_tea = fields.Boolean(string="Sweet tea (legacy)", default=False)
    catering_cookie_qty = fields.Float(string="Chocolate chip cookie", default=0.0)
    catering_baklava_qty = fields.Float(string="Baklava", default=0.0)
    catering_mini_baklava_qty = fields.Float(string="Mini baklava", default=0.0)
    catering_dessert_triangle_qty = fields.Float(string="Assorted Dessert Triangles", default=0.0)
    catering_sweet_tea_qty = fields.Float(string="Sweet tea (gal)", default=0.0)
    catering_unsweet_tea_qty = fields.Float(string="Unsweet tea (gal)", default=0.0)
    catering_extra_ids = fields.One2many(
        "catering.order.extra",
        "order_id",
        string="Extras / add-ons",
        domain=[("is_kitchen_note", "=", False)],
        copy=True,
        help="Menu items, desserts, and tea. Desserts and tea drive the prep sheets. Other picks print under EXTRAS/ADD-ONS.",
    )
    catering_note_ids = fields.One2many(
        "catering.order.extra",
        "order_id",
        string="Kitchen notes",
        domain=[("is_kitchen_note", "=", True)],
        copy=True,
        help="Allergy or dietary notes. No product and no price.",
    )
    catering_packaging = fields.Boolean(string="Individual packaging")
    catering_packaging_qty = fields.Integer(string="Packaging for (people)", default=0)
    catering_packaging_qty_manual = fields.Boolean(default=False, copy=True)
    catering_delivery = fields.Boolean(string="Delivery", default=False, copy=True)
    catering_is_order = fields.Boolean(
        string="Catering order", compute="_compute_catering_is_order"
    )
    catering_legacy_moved = fields.Boolean(
        string="Catering rows migrated", default=False, copy=True
    )
    catering_kitchen_warning = fields.Text(
        string="Kitchen warning", compute="_compute_catering_kitchen_warning"
    )
    catering_paid_warning = fields.Text(
        string="Payment warning", compute="_compute_catering_paid_warning"
    )
    catering_mains_summary = fields.Char(
        string="Mains", compute="_compute_catering_mains_summary"
    )
    catering_pita_cut_style = fields.Selection(
        [
            ("grilled", "Grilled"),
            ("fried", "Fried"),
            ("split", "Split grilled / fried"),
        ],
        string="Cut pita style",
        default="split",
    )
    catering_pita_grilled = fields.Integer(
        string="Split: grilled people",
        help="People who want grilled cut pita. System splits total cut pita by grilled vs fried people. Leave both 0 for half/half.",
    )
    catering_pita_fried = fields.Integer(
        string="Split: fried people",
        help="People who want fried cut pita. System splits total cut pita by grilled vs fried people. Leave both 0 for half/half.",
    )
    catering_food_sheet_id = fields.Many2one(
        "catering.prep.sheet", string="Food Sheet", copy=False
    )
    catering_driver_sheet_id = fields.Many2one(
        "catering.prep.sheet", string="Driver Pull Sheet", copy=False
    )
    catering_prep_sheet_id = fields.Many2one(
        related="catering_food_sheet_id", string="Prep sheet", readonly=False
    )
    catering_food_line_ids = fields.One2many(
        related="catering_food_sheet_id.line_ids",
        string="Food sheet lines",
        readonly=False,
    )
    catering_driver_line_ids = fields.One2many(
        related="catering_driver_sheet_id.line_ids",
        string="Driver sheet lines",
        readonly=False,
    )
    catering_prep_line_ids = fields.One2many(
        related="catering_food_sheet_id.line_ids",
        string="Prep quantities",
        readonly=False,
    )

    @api.depends(
        "catering_main_ids",
        "catering_extra_ids",
        "catering_note_ids",
        "catering_package_type_id",
        "catering_delivery",
        "catering_packaging",
    )
    def _compute_catering_is_order(self):
        for order in self:
            order.catering_is_order = bool(
                order.catering_main_ids
                or order.catering_extra_ids
                or order.catering_note_ids
                or order.catering_package_type_id
                or order.catering_delivery
                or order.catering_packaging
            )

    @api.depends("catering_main_ids.package_type_id", "catering_main_ids.guest_count")
    def _compute_catering_mains_summary(self):
        for order in self:
            order.catering_mains_summary = order._catering_mains_summary_text()

    def _catering_missing_meat_text(self):
        self.ensure_one()
        labels = {
            "steak": ("steak_count", "steak"),
            "salmon": ("salmon_count", "salmon"),
            "lamb": ("lamb_count", "lamb"),
        }
        warnings = []
        Rule = self.env["catering.package.rule"]
        for row in self.catering_main_ids:
            package = row.package_type_id
            if not package:
                continue
            for code, (field_name, label) in labels.items():
                if not (row[field_name] or 0):
                    continue
                option = self.env["catering.main.option"].search(
                    [("code", "=", code)], limit=1
                )
                rule = Rule.search(
                    [
                        ("package_type_id", "=", package.id),
                        ("main_option_id", "=", option.id),
                        ("active", "=", True),
                    ],
                    limit=1,
                )
                if not rule:
                    warnings.append(
                        "No kitchen amount is set for %s on %s - check with the office"
                        % (label, package.name or "this package")
                    )
        return "\n".join(warnings)

    @api.depends(
        "catering_main_ids.package_type_id",
        "catering_main_ids.steak_count",
        "catering_main_ids.salmon_count",
        "catering_main_ids.lamb_count",
    )
    def _compute_catering_kitchen_warning(self):
        for order in self:
            order.catering_kitchen_warning = order._catering_missing_meat_text()

    @api.depends("catering_paid", "amount_total", "catering_payment_ids.amount", "catering_payment_ids.status")
    def _compute_catering_paid_warning(self):
        for order in self:
            order.catering_paid_warning = False
            if not order.catering_paid:
                continue
            payment = order._catering_paid_payment()
            paid = payment.amount if payment else 0.0
            if abs((order.amount_total or 0.0) - (paid or 0.0)) > 0.009:
                order.catering_paid_warning = (
                    "This order is marked Paid, but the order total is %.2f and the amount paid is %.2f."
                    % (order.amount_total or 0.0, paid or 0.0)
                )

    def _catering_mains_summary_text(self):
        self.ensure_one()
        parts = []
        for row in self.catering_main_ids:
            name = row.package_type_id.name or "Main"
            parts.append("%s %s" % (name, row.guest_count or 0))
        return ", ".join(parts)

    def _catering_is_catering_order(self):
        self.ensure_one()
        return bool(
            self.catering_main_ids
            or self.catering_extra_ids
            or self.catering_note_ids
            or self.catering_package_type_id
        )

    @api.constrains(
        "catering_main_ids",
        "catering_extra_ids",
        "catering_note_ids",
        "catering_package_type_id",
        "partner_id",
        "catering_venue_id",
    )
    def _check_catering_customer_and_venue(self):
        """Catering orders need a customer and a venue. Extras-only orders count."""
        for order in self:
            if not order._catering_is_catering_order():
                continue
            missing = []
            if not order.partner_id:
                missing.append("customer")
            if not order.catering_venue_id:
                missing.append("venue")
            if missing:
                raise ValidationError(
                    "A catering order needs a %s before it can be saved."
                    % " and a ".join(missing)
                )

    @api.depends(
        "catering_guest_count",
        "catering_chicken_count",
        "catering_gyro_count",
        "catering_falafel_count",
        "catering_steak_count",
        "catering_salmon_count",
        "catering_lamb_count",
        "catering_main_ids.platter_status",
    )
    def _compute_catering_platter_total(self):
        for order in self:
            total = order._platter_guest_total()
            guests = order.catering_guest_count or 0
            order.catering_platter_total = total
            bad = order.catering_main_ids.filtered(
                lambda row: (row.guest_count or 0) > 0
                and row._platter_guest_total() != (row.guest_count or 0)
            )
            if not order.catering_main_ids:
                if guests <= 0:
                    order.catering_platter_status = "Add a main option, or extras only"
                else:
                    order.catering_platter_status = "Set Guest count"
            elif bad:
                order.catering_platter_status = (
                    "MISMATCH — each main option's platter counts must equal its guests"
                )
            elif guests <= 0:
                order.catering_platter_status = "Set guests on each main option"
            else:
                order.catering_platter_status = "OK — matches Guest count"

    def _platter_guest_total(self):
        self.ensure_one()
        if self.catering_main_ids:
            return sum(row._platter_guest_total() for row in self.catering_main_ids)
        return (
            (self.catering_chicken_count or 0)
            + (self.catering_gyro_count or 0)
            + (self.catering_falafel_count or 0)
            + (self.catering_steak_count or 0)
            + (self.catering_salmon_count or 0)
            + (self.catering_lamb_count or 0)
        )

    def _check_platter_matches_guests(self):
        """Raise if a main is incomplete or platter counts do not equal that row's guests."""
        for order in self:
            if order.catering_main_ids:
                for row in order.catering_main_ids:
                    if not row.package_type_id:
                        raise UserError(
                            "Pick a Package on every Main options row before Compute Prep Sheet."
                        )
                    guests = row.guest_count or 0
                    if guests <= 0:
                        raise UserError(
                            "Set guests on every Main options row before Compute Prep Sheet."
                        )
                    total = row._platter_guest_total()
                    if total != guests:
                        raise UserError(
                            "Platter guest counts must equal guests on each main option.\n\n"
                            "%s\n"
                            "Guests: %s\n"
                            "Chicken %s + Gyro %s + Falafel %s + Steak %s + Salmon %s + Lamb %s = %s\n\n"
                            "Fix the platter numbers so they add up to guests, Save, then Compute again."
                            % (
                                row.package_type_id.name or "Main option",
                                guests,
                                row.chicken_count or 0,
                                row.gyro_count or 0,
                                row.falafel_count or 0,
                                row.steak_count or 0,
                                row.salmon_count or 0,
                                row.lamb_count or 0,
                                total,
                            )
                        )
                continue
            if order.catering_extra_ids or order.catering_note_ids:
                continue
            raise UserError(
                "Add a main option or an extra on the Catering tab before Compute Prep Sheet."
            )

    def _catering_refresh_totals_from_mains(self):
        for order in self:
            rows = order.catering_main_ids
            vals = {
                "catering_guest_count": sum(rows.mapped("guest_count")),
                "catering_chicken_count": sum(rows.mapped("chicken_count")),
                "catering_gyro_count": sum(rows.mapped("gyro_count")),
                "catering_falafel_count": sum(rows.mapped("falafel_count")),
                "catering_steak_count": sum(rows.mapped("steak_count")),
                "catering_salmon_count": sum(rows.mapped("salmon_count")),
                "catering_lamb_count": sum(rows.mapped("lamb_count")),
                "catering_hummus_qty": sum(rows.mapped("hummus_qty")),
                "catering_hummus": any((row.hummus_qty or 0) > 0 for row in rows),
                "catering_package_type_id": rows[:1].package_type_id.id if rows else False,
            }
            if order.catering_packaging and not order.catering_packaging_qty_manual:
                vals["catering_packaging_qty"] = vals["catering_guest_count"]
            order.with_context(
                skip_catering_price_sync=True, skip_catering_total_refresh=True
            ).write(vals)

    def _catering_after_mains_changed(self):
        if self.env.context.get("skip_catering_total_refresh"):
            return
        orders = self.exists()
        orders._catering_refresh_totals_from_mains()
        orders._catering_sync_price_lines()

    def _catering_after_extras_changed(self):
        self.exists()._catering_sync_price_lines()

    @api.onchange("catering_main_ids", "catering_packaging", "catering_guest_count")
    def _onchange_catering_packaging(self):
        for order in self:
            guests = sum(order.catering_main_ids.mapped("guest_count"))
            order.catering_guest_count = guests
            if order.catering_packaging and not order.catering_packaging_qty_manual:
                order.catering_packaging_qty = guests
            if not order.catering_packaging:
                order.catering_packaging_qty = 0
                order.catering_packaging_qty_manual = False

    @api.onchange("catering_packaging_qty")
    def _onchange_catering_packaging_qty(self):
        for order in self:
            if not order.catering_packaging:
                continue
            if (order.catering_packaging_qty or 0) != (order.catering_guest_count or 0):
                order.catering_packaging_qty_manual = True

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._catering_after_mains_changed()
        orders._catering_sync_price_lines()
        return orders

    def write(self, vals):
        if (
            "catering_packaging_qty" in vals
            and "catering_packaging_qty_manual" not in vals
            and not self.env.context.get("skip_catering_total_refresh")
        ):
            vals = dict(vals)
            vals["catering_packaging_qty_manual"] = True
        res = super().write(vals)
        if self.env.context.get("skip_catering_price_sync") or self.env.context.get(
            "skip_catering_total_refresh"
        ):
            return res
        if CATERING_WRITE_FIELDS.intersection(vals):
            if "catering_packaging" in vals:
                for order in self:
                    if order.catering_packaging and not order.catering_packaging_qty_manual:
                        order.with_context(skip_catering_price_sync=True).write(
                            {
                                "catering_packaging_qty": order.catering_guest_count or 0,
                                "catering_packaging_qty_manual": False,
                            }
                        )
                    if not order.catering_packaging:
                        order.with_context(skip_catering_price_sync=True).write(
                            {
                                "catering_packaging_qty": 0,
                                "catering_packaging_qty_manual": False,
                            }
                        )
            self._catering_sync_price_lines()
        return res

    def copy(self, default=None):
        default = dict(default or {})
        default.setdefault("catering_price_sync", True)
        new = super().copy(default)
        generated = new.order_line.filtered("catering_generated")
        if generated:
            generated.with_context(skip_catering_price_sync=True).unlink()
        new.with_context(skip_catering_price_sync=True)._catering_refresh_totals_from_mains()
        new._catering_sync_price_lines()
        return new

    def _catering_sheet_qty(self, sheet_code):
        self.ensure_one()
        total = 0.0
        for extra in self.catering_extra_ids:
            code = extra.sheet_code or (
                extra.product_id.catering_sheet_code if extra.product_id else False
            )
            if code == sheet_code:
                total += extra.quantity or 0.0
        return total

    def _catering_rule_dicts(self, package):
        rules = self.env["catering.package.rule"].search(
            [("package_type_id", "=", package.id), ("active", "=", True)],
            order="sequence, id",
        )
        rule_dicts = []
        for rule in rules:
            rule_dicts.append(
                {
                    "name": rule.name,
                    "item_code": rule.item_code,
                    "uom_name": rule.uom_name,
                    "apply_mode": rule.apply_mode,
                    "qty": rule.qty,
                    "is_addon": rule.is_addon,
                    "option_code": rule.main_option_id.code
                    if rule.main_option_id
                    else None,
                    "sequence": rule.sequence,
                    "display_uom_name": rule.display_uom_name,
                    "display_divisor": rule.display_divisor,
                    "display_round": rule.display_round,
                    "merge_group": rule.merge_group,
                }
            )
        return rule_dicts

    def _catering_address_lines(self, record):
        if not record:
            return []
        lines = []
        street = getattr(record, "street", "") or ""
        street2 = getattr(record, "street2", "") or ""
        if street:
            lines.append(street)
        if street2:
            lines.append(street2)
        city_line = ", ".join(
            part
            for part in (
                record.city or "",
                record.state_id.name if record.state_id else "",
                record.zip or "",
            )
            if part
        )
        if city_line:
            lines.append(city_line)
        return lines

    def _catering_event_text(self, when):
        if not when:
            return ""
        tzname = self.env.user.tz or self.company_id.partner_id.tz or "America/Chicago"
        local = fields.Datetime.context_timestamp(self.with_context(tz=tzname), when)
        hour = int(local.strftime("%I"))
        return "%s %s %d, %d %d:%s %s" % (
            local.strftime("%a"),
            local.strftime("%b"),
            local.day,
            local.year,
            hour,
            local.strftime("%M"),
            local.strftime("%p"),
        )

    def _catering_header_vals(self, sheet_type):
        self.ensure_one()
        partner = self.partner_id
        vals = {
            "header_order_number": self.name or "",
            "guest_count": self.catering_guest_count or 0,
            "header_mains": self._catering_mains_summary_text(),
            "header_warning": self._catering_missing_meat_text()
            if sheet_type == "food"
            else "",
        }
        if sheet_type == "driver":
            client_name = partner.display_name if partner else ""
            client_phone = (partner.phone or partner.mobile or "") if partner else ""
            vals["header_partner_name"] = client_name
            vals["header_partner_phone"] = client_phone
            lines = ["Deliver to"]
            venue = self.catering_venue_id
            if venue:
                lines.append(venue.name or "")
                address_lines = self._catering_address_lines(venue)
                if address_lines:
                    lines.extend(address_lines)
                else:
                    lines.append("ADDRESS MISSING - check with the office")
                if venue.contact_name:
                    lines.append(venue.contact_name)
                if venue.phone:
                    lines.append(venue.phone)
                vals["header_partner_address"] = "\n".join(address_lines)
            else:
                address_lines = self._catering_address_lines(partner)
                lines.extend(address_lines)
                vals["header_partner_address"] = "\n".join(address_lines)
            lines.append("Client")
            if client_name:
                lines.append(client_name)
            if client_phone:
                lines.append(client_phone)
            vals["header_deliver_to"] = "\n".join(line for line in lines if line)
        else:
            event = getattr(self, "commitment_date", False) or self.date_order
            vals["header_event_date"] = self._catering_event_text(event)
            vals["header_ready_time"] = ""
        return vals

    def _ensure_sheet(self, sheet_type, existing):
        PrepSheet = self.env["catering.prep.sheet"]
        title = "Food Sheet" if sheet_type == "food" else "Driver Pull Sheet"
        header = self._catering_header_vals(sheet_type)
        if not existing:
            sheet = PrepSheet.create(
                {
                    "name": "%s %s" % (title, self.name or "draft"),
                    "sheet_type": sheet_type,
                    "order_id": self.id,
                    **header,
                }
            )
            return sheet
        existing.write({"name": "%s %s" % (title, self.name or "draft"), **header})
        existing.line_ids.unlink()
        return existing

    def action_compute_catering_prep(self):
        self._check_platter_matches_guests()
        PrepLine = self.env["catering.prep.sheet.line"]
        strip_codes = (
            "cookie",
            "baklava",
            "mini_baklava",
            "dessert_triangle",
            "sweet_tea",
            "unsweet_tea",
            "dessert_plate",
        )
        paper_codes = ("plate", "napkin", "plasticware")
        for order in self:
            raw_rows = []
            for row in order.catering_main_ids:
                option_counts = {
                    "chicken": row.chicken_count or 0,
                    "gyro": row.gyro_count or 0,
                    "falafel": row.falafel_count or 0,
                    "steak": row.steak_count or 0,
                    "salmon": row.salmon_count or 0,
                    "lamb": row.lamb_count or 0,
                }
                hummus_qty = row.hummus_qty or 0
                raw = compute_prep_lines(
                    order._catering_rule_dicts(row.package_type_id),
                    guest_count=row.guest_count or 0,
                    option_counts=option_counts,
                    hummus=bool(hummus_qty),
                    hummus_count=hummus_qty,
                    pita_style=order.catering_pita_cut_style or "split",
                    pita_grilled=order.catering_pita_grilled or 0.0,
                    pita_fried=order.catering_pita_fried or 0.0,
                )
                raw = [
                    r
                    for r in raw
                    if r.get("item_code") not in strip_codes
                    and r.get("item_code") not in paper_codes
                ]
                raw_rows.append(raw)
            raw = combine_prep_lines(raw_rows)
            raw.extend(paper_goods_lines(order.catering_guest_count or 0))
            cookie_qty = order._catering_sheet_qty("cookie")
            baklava_qty = order._catering_sheet_qty("baklava")
            mini_baklava_qty = order._catering_sheet_qty("mini_baklava")
            dessert_triangle_qty = order._catering_sheet_qty("dessert_triangle")
            sweet_tea_qty = order._catering_sheet_qty("sweet_tea")
            unsweet_tea_qty = order._catering_sheet_qty("unsweet_tea")
            opt_in = build_opt_in_extras(
                cookie_qty=cookie_qty,
                baklava_qty=baklava_qty,
                mini_baklava_qty=mini_baklava_qty,
                dessert_triangle_qty=dessert_triangle_qty,
                sweet_tea_qty=sweet_tea_qty,
                unsweet_tea_qty=unsweet_tea_qty,
                guest_count=order.catering_guest_count or 0,
            )
            dessert_notes = {}
            for extra in order.catering_extra_ids:
                code = extra.sheet_code or (
                    extra.product_id.catering_sheet_code if extra.product_id else False
                )
                note = (extra.note or "").strip()
                if code and note:
                    dessert_notes.setdefault(code, []).append(note)
            for line in opt_in:
                notes = dessert_notes.get(line.get("item_code") or "")
                if notes:
                    line["name"] = "%s — %s" % (line["name"], "; ".join(notes))
            enriched = enrich_lines(
                raw,
                needs_ice=order.catering_needs_ice,
                include_opt_in=opt_in,
            )
            enriched = enriched + build_service_lines(
                enriched,
                sweet_tea_qty=sweet_tea_qty,
                unsweet_tea_qty=unsweet_tea_qty,
                needs_ice=order.catering_needs_ice,
            )
            sheet_extras = []
            for extra in order.catering_extra_ids:
                code = extra.sheet_code or (
                    extra.product_id.catering_sheet_code if extra.product_id else False
                )
                if code in SHEET_DESSERT_CODES or code in SHEET_TEA_CODES:
                    continue
                sheet_extras.append(
                    {
                        "name": extra.name,
                        "quantity": extra.quantity,
                        "uom_name": extra.uom_name,
                        "note": extra.note,
                    }
                )
            for note in order.catering_note_ids:
                sheet_extras.append(
                    {
                        "name": note.name or note.note or "Kitchen note",
                        "quantity": note.quantity or 1.0,
                        "uom_name": note.uom_name or "",
                        "note": note.note if note.name else "",
                        "kitchen_note": True,
                    }
                )
            enriched = append_order_extras(enriched, sheet_extras)

            food = order._ensure_sheet("food", order.catering_food_sheet_id)
            driver = order._ensure_sheet("driver", order.catering_driver_sheet_id)
            order.with_context(skip_catering_prep=True, skip_catering_price_sync=True).write(
                {
                    "catering_food_sheet_id": food.id,
                    "catering_driver_sheet_id": driver.id,
                }
            )
            for sheet_type, sheet in (("food", food), ("driver", driver)):
                vals_list = []
                for line in lines_for_sheet(enriched, sheet_type):
                    vals_list.append(
                        {
                            "sheet_id": sheet.id,
                            "sequence": line["sequence"],
                            "name": line["name"],
                            "item_code": line.get("item_code"),
                            "quantity": 0.0 if line.get("is_section") else float(line.get("quantity") or 0.0),
                            "qty_display": ""
                            if line.get("is_section")
                            else (line.get("qty_display") or ""),
                            "uom_name": line.get("uom_name") or "",
                            "category": line.get("category"),
                            "is_section": bool(line.get("is_section")),
                        }
                    )
                if vals_list:
                    PrepLine.create(vals_list)

        self.invalidate_recordset()
        food_n = sum(len(o.catering_food_sheet_id.line_ids) for o in self)
        driver_n = sum(len(o.catering_driver_sheet_id.line_ids) for o in self)
        for order in self:
            order.message_post(
                body=(
                    "Catering prep computed. Food Sheet lines: %s. Driver Pull Sheet lines: %s."
                    % (len(order.catering_food_sheet_id.line_ids), len(order.catering_driver_sheet_id.line_ids))
                )
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Prep sheets computed",
                "message": "Food lines: %s. Driver lines: %s. Scroll down for previews."
                % (food_n, driver_n),
                "type": "success",
                "sticky": False,
            },
        }

    def action_open_food_sheet(self):
        self.ensure_one()
        if not self.catering_food_sheet_id:
            self.action_compute_catering_prep()
        if not self.catering_food_sheet_id:
            raise UserError(
                "Compute Prep Sheet first. Add a main option or an extra on the Catering tab."
            )
        return {
            "type": "ir.actions.act_window",
            "name": "Food Sheet",
            "res_model": "catering.prep.sheet",
            "view_mode": "form",
            "res_id": self.catering_food_sheet_id.id,
            "target": "current",
        }

    def action_open_driver_sheet(self):
        self.ensure_one()
        if not self.catering_driver_sheet_id:
            self.action_compute_catering_prep()
        if not self.catering_driver_sheet_id:
            raise UserError(
                "Compute Prep Sheet first. Add a main option or an extra on the Catering tab."
            )
        return {
            "type": "ir.actions.act_window",
            "name": "Driver Pull Sheet",
            "res_model": "catering.prep.sheet",
            "view_mode": "form",
            "res_id": self.catering_driver_sheet_id.id,
            "target": "current",
        }

    def action_add_kitchen_note(self):
        self.ensure_one()
        self.env["catering.order.extra"].create(
            {
                "order_id": self.id,
                "is_kitchen_note": True,
                "name": "Kitchen note",
                "quantity": 1.0,
            }
        )
        return True
