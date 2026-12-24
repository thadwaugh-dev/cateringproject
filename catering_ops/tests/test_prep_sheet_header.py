"""Prep sheet headers: venue delivery address and local event time."""

from datetime import datetime

from odoo.tests.common import TransactionCase, tagged


@tagged("catering_ops", "post_install", "-at_install")
class TestPrepSheetHeader(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.package = cls.env["catering.package.type"].create(
            {"name": "Header Test Package", "code": "header_pkg"}
        )
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Sample Client",
                "phone": "479-555-0100",
                "street": "100 Client Street",
                "street2": "Apt 4",
                "city": "Fayetteville",
                "zip": "72701",
            }
        )
        cls.venue = cls.env["catering.venue"].create(
            {
                "name": "Sample Clinic",
                "contact_name": "Front desk",
                "phone": "479-555-0199",
                "street": "200 Venue Drive",
                "city": "Fayetteville",
                "zip": "72703",
            }
        )

    def _order(self, venue=None, when=None):
        vals = {
            "partner_id": self.partner.id,
        }
        if venue:
            vals["catering_venue_id"] = venue.id
        if when:
            vals["commitment_date"] = when
        order = self.env["sale.order"].create(vals)
        self.env["catering.order.main"].create(
            {
                "order_id": order.id,
                "package_type_id": self.package.id,
                "guest_count": 1,
                "chicken_count": 1,
            }
        )
        return order

    def test_driver_header_uses_venue_address_not_client_address(self):
        order = self._order(self.venue)
        header = order._catering_header_vals("driver")
        text = header["header_deliver_to"]
        self.assertIn("Deliver to", text)
        self.assertIn("Sample Clinic", text)
        self.assertIn("200 Venue Drive", text)
        self.assertIn("Front desk", text)
        self.assertIn("479-555-0199", text)
        self.assertIn("Client", text)
        self.assertIn("Sample Client", text)
        self.assertIn("479-555-0100", text)
        self.assertNotIn("100 Client Street", text)
        self.assertNotIn("Apt 4", text)

    def test_driver_header_falls_back_to_client_address_without_venue(self):
        order = self._order(self.venue)
        self.env.cr.execute(
            "UPDATE sale_order SET catering_venue_id = NULL WHERE id = %s",
            (order.id,),
        )
        order.invalidate_recordset(["catering_venue_id"])
        text = order._catering_header_vals("driver")["header_deliver_to"]
        self.assertIn("Deliver to", text)
        self.assertIn("100 Client Street", text)
        self.assertIn("Apt 4", text)
        self.assertIn("Client", text)
        self.assertNotIn("ADDRESS MISSING", text)

    def test_driver_header_venue_without_address(self):
        bare = self.env["catering.venue"].create({"name": "Sample Pickup"})
        order = self._order(bare)
        text = order._catering_header_vals("driver")["header_deliver_to"]
        self.assertIn("Sample Pickup", text)
        self.assertIn("ADDRESS MISSING - check with the office", text)
        self.assertNotIn("100 Client Street", text)

    def test_food_event_time_january_chicago(self):
        self.env.user.tz = "America/Chicago"
        order = self._order(self.venue, datetime(2027, 1, 14, 17, 30, 0))
        text = order._catering_header_vals("food")["header_event_date"]
        self.assertEqual(text, "Thu Jan 14, 2027 11:30 AM")

    def test_food_event_time_july_chicago_daylight(self):
        self.env.user.tz = "America/Chicago"
        order = self._order(self.venue, datetime(2027, 7, 14, 16, 30, 0))
        text = order._catering_header_vals("food")["header_event_date"]
        self.assertEqual(text, "Wed Jul 14, 2027 11:30 AM")

    def test_recompute_refreshes_existing_sheet_header(self):
        self.env.user.tz = "America/Chicago"
        order = self._order(self.venue, datetime(2027, 1, 14, 17, 30, 0))
        order.action_compute_catering_prep()
        sheet = order.catering_food_sheet_id
        sheet.header_event_date = "stale"
        order.commitment_date = datetime(2027, 1, 15, 17, 30, 0)
        order.action_compute_catering_prep()
        self.assertEqual(order.catering_food_sheet_id, sheet)
        self.assertEqual(sheet.header_event_date, "Fri Jan 15, 2027 11:30 AM")
