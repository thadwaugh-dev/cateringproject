#!/bin/bash
# Remove saved Stripe card tokens copied from the test-mode workbench.
# Test cus_ and pm_ ids belong to the test Stripe account. A live key cannot
# charge them. If they stay, Charge tries the saved test card, Stripe rejects
# it, and the order is marked failed instead of opening the card page.
# Payment history rows are left in place. This does not change payment code.
set -euo pipefail

DB_NAME="${DB_NAME:-CateringOps}"

echo "Saved card rows before:"
sudo -u postgres psql -d "$DB_NAME" -c "SELECT count(*) AS saved_cards FROM catering_partner_card;"

sudo -u postgres psql -d "$DB_NAME" -c "DELETE FROM catering_partner_card;"

echo "Saved card rows after:"
sudo -u postgres psql -d "$DB_NAME" -c "SELECT count(*) AS saved_cards FROM catering_partner_card;"
echo "Customers will enter a card again on the next live charge. Paid orders stay paid."
