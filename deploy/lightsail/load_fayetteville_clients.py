# Fayetteville client loader. Validate with system Python, or run inside Odoo shell.
# Output uses counts, loader keys, and problem types only.
import csv
import html
import os
import re
import sys

CLIENT_HEADERS = [
    "client_key", "external_id", "name", "first_name", "last_name", "name_as_written",
    "business", "business_source", "email", "phone", "extra_phone", "billing_street",
    "billing_street2", "billing_city", "billing_state", "billing_zip", "preferred_venue_keys",
    "preferred_venue_names", "delivery_instructions", "tax_exempt_note", "standing_order_notes",
    "order_sheets", "pickup_sheets", "delivery_sheets", "first_order_date", "latest_order_date",
    "source_files", "source_sheets", "company", "flags", "lr_overlap", "confidence", "business_key",
]
BUSINESS_HEADERS = [
    "business_key", "external_id", "name", "is_company", "contact_client_keys", "contact_names",
    "company", "flags",
]
VENUE_HEADERS = [
    "venue_key", "external_id", "name", "alternate_names", "contact_name", "phone", "street",
    "street2", "city", "state", "zip", "country", "notes", "preferred_by_client_keys",
    "preferred_by_names", "source_sheets", "company", "flags", "rep_client_keys", "rep_names",
    "rep_count", "tabs", "headcounts_seen", "fulfilment_seen", "usual_orders",
    "diet_allergy_notes", "review_notes",
]
LINK_HEADERS = [
    "rep_client_key", "rep_name", "venue_key", "venue_name", "clinic_name_on_tab", "source_file",
    "tab", "order_date", "fulfilment", "headcount", "link_basis",
]
FILES = {
    "clients.csv": CLIENT_HEADERS,
    "businesses.csv": BUSINESS_HEADERS,
    "venues.csv": VENUE_HEADERS,
    "rep_clinics.csv": LINK_HEADERS,
}
CARD_RE = re.compile(r"(?:\d[ \-]*){13,19}")


def luhn_ok(digits):
    total = 0
    reverse = digits[::-1]
    for index, char in enumerate(reverse):
        number = ord(char) - 48
        if index % 2 == 1:
            number *= 2
            if number > 9:
                number -= 9
        total += number
    return total % 10 == 0


def split_keys(value):
    if not value:
        return []
    return [part.strip() for part in value.split(";") if part.strip()]


def read_csv(folder, filename, headers):
    path = os.path.join(folder, filename)
    if not os.path.isfile(path):
        raise SystemExit("MISSING_FILE %s" % filename)
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        found = reader.fieldnames or []
        missing = [name for name in headers if name not in found]
        if missing:
            raise SystemExit("MISSING_COLUMNS %s %s" % (filename, ",".join(missing)))
        rows = []
        for index, row in enumerate(reader, start=2):
            clean = {key: (row.get(key) or "").strip() for key in headers}
            clean["_row"] = index
            rows.append(clean)
            for column in headers:
                cell = clean[column]
                for match in CARD_RE.finditer(cell):
                    digits = re.sub(r"\D", "", match.group(0))
                    if 13 <= len(digits) <= 19 and luhn_ok(digits):
                        raise SystemExit(
                            "CARD_NUMBER %s row %s column %s" % (filename, index, column)
                        )
        return rows


def require_unique(rows, field, filename):
    seen = {}
    for row in rows:
        key = row[field]
        if not key:
            raise SystemExit("BLANK_KEY %s row %s column %s" % (filename, row["_row"], field))
        if key in seen:
            raise SystemExit("DUPLICATE_KEY %s %s" % (filename, key))
        seen[key] = row
    return seen


def validate_folder(folder):
    clients = read_csv(folder, "clients.csv", CLIENT_HEADERS)
    businesses = read_csv(folder, "businesses.csv", BUSINESS_HEADERS)
    venues = read_csv(folder, "venues.csv", VENUE_HEADERS)
    links = read_csv(folder, "rep_clinics.csv", LINK_HEADERS)
    client_keys = require_unique(clients, "client_key", "clients.csv")
    business_keys = require_unique(businesses, "business_key", "businesses.csv")
    venue_keys = require_unique(venues, "venue_key", "venues.csv")
    external_ids = {}
    for filename, rows in (
        ("clients.csv", clients),
        ("businesses.csv", businesses),
        ("venues.csv", venues),
    ):
        for row in rows:
            external_id = row["external_id"]
            if not external_id:
                raise SystemExit(
                    "BLANK_KEY %s row %s column external_id" % (filename, row["_row"])
                )
            if external_id in external_ids:
                raise SystemExit("DUPLICATE_KEY external_id %s" % external_id)
            external_ids[external_id] = filename
            if row.get("company") and row["company"] != "Fayetteville":
                raise SystemExit("BAD_COMPANY %s %s" % (filename, row.get("client_key") or row.get("business_key") or row.get("venue_key")))
            if not row.get("name"):
                raise SystemExit("BLANK_NAME %s row %s" % (filename, row["_row"]))
    for row in clients:
        if row["business_key"] and row["business_key"] not in business_keys:
            raise SystemExit("UNKNOWN_KEY clients.csv %s business_key" % row["client_key"])
        for venue_key in split_keys(row["preferred_venue_keys"]):
            if venue_key not in venue_keys:
                raise SystemExit("UNKNOWN_KEY clients.csv %s venue" % row["client_key"])
    for row in links:
        if row["rep_client_key"] not in client_keys:
            raise SystemExit("UNKNOWN_KEY rep_clinics.csv %s" % row["rep_client_key"])
        if row["venue_key"] not in venue_keys:
            raise SystemExit("UNKNOWN_KEY rep_clinics.csv %s" % row["venue_key"])
    return {
        "clients": clients,
        "businesses": businesses,
        "venues": venues,
        "links": links,
    }


def digits_phone(value):
    digits = re.sub(r"\D", "", value or "")
    if len(digits) >= 10:
        return digits[-10:]
    return digits


def norm_name(value):
    return " ".join((value or "").split()).casefold()


def xmlid_name(external_id):
    if external_id.startswith("__import__."):
        return external_id.split(".", 1)[1]
    return external_id


def venue_street(row):
    street = row["street"]
    street2 = row["street2"]
    if street and street2:
        return "%s, %s" % (street, street2)
    return street or street2


def venue_notes(row):
    notes = ""
    for piece in (row["notes"], row["diet_allergy_notes"]):
        piece = (piece or "").strip()
        if piece and piece not in notes:
            notes = piece if not notes else notes + "\n" + piece
    return notes


def venue_state_needed(row):
    city = row["city"]
    zip_code = row["zip"]
    if not city and not zip_code:
        return False
    if zip_code and not zip_code.startswith("72"):
        return False
    return True


class Loader:
    def __init__(self, env, data, apply_changes):
        self.env = env
        self.data = data
        self.apply = apply_changes
        self.counts = {
            "business_create": 0,
            "business_update": 0,
            "business_adopt": 0,
            "client_create": 0,
            "client_update": 0,
            "client_adopt": 0,
            "venue_create": 0,
            "venue_update": 0,
            "venue_adopt": 0,
            "link_add": 0,
        }
        companies = env["res.company"].search([("name", "=", "Fayetteville")])
        if len(companies) != 1:
            raise SystemExit("FAYETTEVILLE_COMPANY count %s" % len(companies))
        self.fay = companies[0]
        self.us = env.ref("base.us")
        self.arkansas = env["res.country.state"].search(
            [("code", "=", "AR"), ("country_id", "=", self.us.id)], limit=1
        )
        self.business_ids = {}
        self.client_ids = {}
        self.venue_ids = {}

    def xmlid_record(self, model, external_id):
        name = xmlid_name(external_id)
        data = self.env["ir.model.data"].search(
            [("module", "=", "__import__"), ("name", "=", name), ("model", "=", model)],
            limit=1,
        )
        if not data:
            return self.env[model]
        return self.env[model].browse(data.res_id).exists()

    def ensure_xmlid(self, model, external_id, record):
        name = xmlid_name(external_id)
        data = self.env["ir.model.data"].search(
            [("module", "=", "__import__"), ("name", "=", name)], limit=1
        )
        if data:
            if data.model != model or data.res_id != record.id:
                raise SystemExit("XMLID_CONFLICT %s" % name)
            return
        if self.apply:
            self.env["ir.model.data"].create(
                {
                    "module": "__import__",
                    "name": name,
                    "model": model,
                    "res_id": record.id,
                    "noupdate": True,
                }
            )

    def unique_match(self, records, key, kind):
        if len(records) > 1:
            raise SystemExit("AMBIGUOUS %s %s" % (kind, key))
        return records[:1]

    def match_partner(self, row, is_company, key):
        Partner = self.env["res.partner"].with_context(active_test=False)
        found = self.xmlid_record("res.partner", row["external_id"])
        if found:
            if found.company_id and found.company_id != self.fay:
                raise SystemExit("XMLID_OTHER_COMPANY %s" % key)
            return found, "xmlid"
        domain_base = [("company_id", "=", self.fay.id), ("is_company", "=", is_company)]
        phone = digits_phone(row.get("phone"))
        if phone:
            candidates = Partner.search(domain_base + [("phone", "!=", False)])
            matched = candidates.filtered(lambda partner: digits_phone(partner.phone) == phone)
            hit = self.unique_match(matched, key, "partner_phone")
            if hit:
                return hit, "adopt"
        email = (row.get("email") or "").strip().lower()
        if email:
            matched = Partner.search(domain_base + [("email", "=ilike", email)])
            hit = self.unique_match(matched, key, "partner_email")
            if hit:
                return hit, "adopt"
        name = norm_name(row.get("name"))
        if name:
            candidates = Partner.search(domain_base)
            matched = candidates.filtered(lambda partner: norm_name(partner.name) == name)
            hit = self.unique_match(matched, key, "partner_name")
            if hit:
                return hit, "adopt"
        return Partner, "create"

    def match_venue(self, row):
        Venue = self.env["catering.venue"].with_context(active_test=False)
        found = self.xmlid_record("catering.venue", row["external_id"])
        if found:
            if found.company_id != self.fay:
                raise SystemExit("XMLID_OTHER_COMPANY %s" % row["venue_key"])
            return found, "xmlid"
        domain_base = [("company_id", "=", self.fay.id)]
        phone = digits_phone(row.get("phone"))
        if phone:
            candidates = Venue.search(domain_base + [("phone", "!=", False)])
            matched = candidates.filtered(lambda venue: digits_phone(venue.phone) == phone)
            hit = self.unique_match(matched, row["venue_key"], "venue_phone")
            if hit:
                return hit, "adopt"
        name = norm_name(row.get("name"))
        candidates = Venue.search(domain_base)
        matched = candidates.filtered(lambda venue: norm_name(venue.name) == name)
        hit = self.unique_match(matched, row["venue_key"], "venue_name")
        if hit:
            return hit, "adopt"
        return Venue, "create"

    def fill_char(self, record, field, value):
        if not value:
            return False
        current = record[field]
        if current:
            return False
        if self.apply:
            record[field] = value
        return True

    def load_businesses(self):
        for row in self.data["businesses"]:
            record, how = self.match_partner(row, True, row["business_key"])
            if how == "create":
                self.counts["business_create"] += 1
                if self.apply:
                    record = self.env["res.partner"].create(
                        {
                            "name": row["name"],
                            "is_company": True,
                            "company_id": self.fay.id,
                            "customer_rank": 1,
                        }
                    )
            else:
                changed = self.fill_char(record, "name", row["name"])
                if how == "adopt":
                    self.counts["business_adopt"] += 1
                elif changed:
                    self.counts["business_update"] += 1
            if self.apply:
                self.ensure_xmlid("res.partner", row["external_id"], record)
                self.business_ids[row["business_key"]] = record.id
            else:
                self.business_ids[row["business_key"]] = record.id if record else 0

    def comment_html(self, text):
        return "<p>%s</p>" % html.escape(text)

    def load_clients(self):
        for row in self.data["clients"]:
            record, how = self.match_partner(row, False, row["client_key"])
            parent_id = self.business_ids.get(row["business_key"]) or False
            if how == "create":
                self.counts["client_create"] += 1
                if self.apply:
                    vals = {
                        "name": row["name"],
                        "is_company": False,
                        "company_id": self.fay.id,
                        "customer_rank": 1,
                        "email": row["email"] or False,
                        "phone": row["phone"] or False,
                        "mobile": row["extra_phone"] or False,
                        "street": row["billing_street"] or False,
                        "street2": row["billing_street2"] or False,
                        "city": row["billing_city"] or False,
                        "zip": row["billing_zip"] or False,
                    }
                    if parent_id:
                        vals["parent_id"] = parent_id
                    if row["standing_order_notes"]:
                        vals["comment"] = self.comment_html(row["standing_order_notes"])
                    record = self.env["res.partner"].create(vals)
            else:
                changed = False
                changed |= self.fill_char(record, "email", row["email"])
                changed |= self.fill_char(record, "phone", row["phone"])
                changed |= self.fill_char(record, "mobile", row["extra_phone"])
                changed |= self.fill_char(record, "street", row["billing_street"])
                changed |= self.fill_char(record, "street2", row["billing_street2"])
                changed |= self.fill_char(record, "city", row["billing_city"])
                changed |= self.fill_char(record, "zip", row["billing_zip"])
                if parent_id and not record.parent_id:
                    changed = True
                    if self.apply:
                        record.parent_id = parent_id
                if row["standing_order_notes"] and not record.comment:
                    changed = True
                    if self.apply:
                        record.comment = self.comment_html(row["standing_order_notes"])
                if self.apply and record.customer_rank < 1:
                    record.customer_rank = 1
                if how == "adopt":
                    self.counts["client_adopt"] += 1
                elif changed:
                    self.counts["client_update"] += 1
            if self.apply:
                self.ensure_xmlid("res.partner", row["external_id"], record)
            self.client_ids[row["client_key"]] = record.id if record else 0

    def load_venues(self):
        for row in self.data["venues"]:
            record, how = self.match_venue(row)
            street = venue_street(row)
            notes = venue_notes(row)
            state = self.arkansas if venue_state_needed(row) and self.arkansas else False
            country = self.us if (street or row["city"] or row["zip"] or row["country"]) else False
            if how == "create":
                self.counts["venue_create"] += 1
                if self.apply:
                    record = self.env["catering.venue"].create(
                        {
                            "name": row["name"],
                            "contact_name": row["contact_name"] or False,
                            "phone": row["phone"] or False,
                            "street": street or False,
                            "city": row["city"] or False,
                            "zip": row["zip"] or False,
                            "state_id": state.id if state else False,
                            "country_id": country.id if country else False,
                            "notes": notes or False,
                            "company_id": self.fay.id,
                        }
                    )
            else:
                changed = False
                changed |= self.fill_char(record, "contact_name", row["contact_name"])
                changed |= self.fill_char(record, "phone", row["phone"])
                changed |= self.fill_char(record, "street", street)
                changed |= self.fill_char(record, "city", row["city"])
                changed |= self.fill_char(record, "zip", row["zip"])
                if state and not record.state_id:
                    changed = True
                    if self.apply:
                        record.state_id = state.id
                if country and not record.country_id:
                    changed = True
                    if self.apply:
                        record.country_id = country.id
                if notes:
                    current = record.notes or ""
                    merged = current
                    for piece in notes.split("\n"):
                        if piece and piece not in merged:
                            merged = piece if not merged else merged + "\n" + piece
                    if merged != current:
                        changed = True
                        if self.apply:
                            record.notes = merged
                if how == "adopt":
                    self.counts["venue_adopt"] += 1
                elif changed:
                    self.counts["venue_update"] += 1
            if self.apply:
                self.ensure_xmlid("catering.venue", row["external_id"], record)
            self.venue_ids[row["venue_key"]] = record.id if record else 0

    def load_links(self):
        wanted = {}
        for row in self.data["clients"]:
            wanted.setdefault(row["client_key"], set()).update(split_keys(row["preferred_venue_keys"]))
        for row in self.data["links"]:
            wanted.setdefault(row["rep_client_key"], set()).add(row["venue_key"])
        for client_key, venue_keys in wanted.items():
            partner_id = self.client_ids.get(client_key)
            if not partner_id and self.apply:
                raise SystemExit("MISSING_CLIENT %s" % client_key)
            partner = self.env["res.partner"].browse(partner_id) if partner_id else self.env["res.partner"]
            for venue_key in sorted(venue_keys):
                venue_id = self.venue_ids.get(venue_key)
                if self.apply and (not partner_id or not venue_id):
                    raise SystemExit("MISSING_LINK %s %s" % (client_key, venue_key))
                already = bool(partner_id and venue_id and venue_id in partner.catering_preferred_venue_ids.ids)
                if not already:
                    self.counts["link_add"] += 1
                    if self.apply:
                        partner.write({"catering_preferred_venue_ids": [(4, venue_id)]})

    def run(self):
        print("Mode: %s" % ("apply" if self.apply else "preview"))
        self.load_businesses()
        self.load_clients()
        self.load_venues()
        if os.environ.get("FAY_CLIENTS_FAIL") == "1" and self.apply:
            raise RuntimeError("FORCED_FAILURE")
        self.load_links()
        for key in (
            "business_create", "business_update", "business_adopt",
            "client_create", "client_update", "client_adopt",
            "venue_create", "venue_update", "venue_adopt", "link_add",
        ):
            print("%s %s" % (key, self.counts[key]))
        print(
            "rows clients %s businesses %s venues %s links %s"
            % (
                len(self.data["clients"]),
                len(self.data["businesses"]),
                len(self.data["venues"]),
                len(self.data["links"]),
            )
        )
        if self.apply:
            self.env.cr.commit()
            print("Apply finished.")
        else:
            self.env.cr.rollback()
            print("Preview only. Re-run with --apply to write these changes.")


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--validate":
        validate_folder(sys.argv[2])
        print("VALIDATE_OK")
        return
    folder = os.environ.get("FAY_CLIENTS_FOLDER")
    if not folder:
        raise SystemExit("MISSING_FOLDER")
    data = validate_folder(folder)
    loader = Loader(env, data, os.environ.get("FAY_CLIENTS_APPLY") == "1")
    try:
        loader.run()
    except Exception:
        env.cr.rollback()
        raise


if __name__ == "__main__" and len(sys.argv) >= 2 and sys.argv[1] == "--validate":
    main()
elif os.environ.get("FAY_CLIENTS_FOLDER") and "env" in globals():
    main()
