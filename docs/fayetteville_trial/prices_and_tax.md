# Fayetteville prices and tax — what to fill in

This module does not store package prices, dessert prices, tea prices, a delivery fee, a service fee, or a tip. It also does not seed sales-tax records. Charge and the invoice both use the normal Odoo order total (`sale.order.amount_total`), which is the sum of the Order Lines tab, including tax. Prep-sheet quantities do not become prices.

Switch the company menu to **Fayetteville** before you create Fayetteville products, taxes, or the trial order. Little Rock records stay on Little Rock.

The repo has no dollar amounts. Copy names you see on Little Rock, then type the Fayetteville amounts yourself. Do not guess a tax rate from this page.

## What the charge and the invoice read

On the quotation, Order Lines tab (standard Odoo, not the Catering tab):

| Field | What it does |
| --- | --- |
| Product | `product_id`. The product’s sales price is the starting unit price. |
| Quantity | `product_uom_qty`. Guest count does **not** fill this in. |
| Unit Price | `price_unit`. This is the number that is charged. |
| Discount | `discount`, if you use one. |
| Taxes | `tax_id`. Comes from the product’s customer taxes, then the fiscal position can swap them. |

On the quotation header:

| Field | What it does |
| --- | --- |
| Customer | `partner_id`. Supplies the default pricelist and fiscal position. |
| Pricelist | `pricelist_id`. Can change the unit price before you edit the line. |
| Fiscal Position | `fiscal_position_id`. Can remap the tax on the line. |
| Company | Must be **Fayetteville** for this trial. The Fayetteville Stripe key is used only for this company. |

There is no other fee field on the catering order. A delivery fee, service fee, or tip is charged only if you add it as its own order line.

## Catering tab — quantities only

These fields print on the Food Sheet and Driver Pull Sheet. They do not have a price, and they are not copied onto the invoice.

Packages (one shared list, same records Little Rock uses):

- Little Greek Buffet
- Build Your Own Pita Bar
- Greek Salad

Guest and protein counts: Guest count, Chicken, Gyro, Falafel, Steak, Salmon, Lamb, Hummus for (people).

Desserts (quantity, not a product): Chocolate chip cookie, Baklava, Mini baklava, Assorted Dessert Triangles.

Tea (gallons, not a product): Sweet tea (gal), Unsweet tea (gal), Needs ice.

Extras / add-ons: Item, Quantity, Unit, Note. Free text. No price.

## Products to create while Fayetteville is selected

Sales → Products → Products. For each product set Sales Price (`list_price`) and Customer Taxes (`taxes_id`). Leave Company empty only if the same product and the same price should be shared. A Fayetteville-only price should be a product whose Company is Fayetteville, or a Fayetteville pricelist.

Suggested lines for a real order, matched to what the sheets already count. Prices are blank on purpose.

| You will charge | How it gets onto the order | Little Rock reference |
| --- | --- | --- |
| Package, per guest | Order line. Quantity = guest count, Unit Price = your per-guest price. Package on the Catering tab does not set this. | No product is seeded. If Little Rock quotations already use a product, reuse that product name. |
| Hummus, when it is billed apart from the package | Separate order line. Hummus for (people) is only the kitchen quantity. | No product is seeded. |
| Chocolate chip cookie, Baklava, Mini baklava, Assorted Dessert Triangles | Separate order line for each dessert you bill. The Catering qty is the kitchen count and the dessert-plate count. | No product is seeded. |
| Sweet tea, unsweet tea | Separate order line if tea is billed. Gallons on the Catering tab drive cups, ice, and sweeteners. | No product is seeded. |
| Each extra (platter, extra chicken, rice pan, side salad, spinach pie) | Separate order line if it is billed. The Extras list is the kitchen printout. | No product is seeded. |
| Delivery fee | Separate order line. Not modeled. | Add one only if Little Rock quotations already have a delivery product. Use that product’s name. |
| Service fee or tip | Separate order line. Not modeled. | Add one only if Little Rock quotations already have that product. |

## Tax and fiscal position

`catering_ops` does not create taxes. Fayetteville was created with a name, a currency, and a country only. It does not inherit Little Rock’s tax records.

While **Little Rock** is selected, open Accounting → Configuration → Taxes and Accounting → Configuration → Fiscal Positions. Write down the tax name, the rate, and the fiscal position name that are actually on a Little Rock catering quotation (the Taxes column on the order line). This repo does not contain those names.

While **Fayetteville** is selected:

1. Accounting → Configuration → Taxes → New. Type the Fayetteville rate. Tax Type: Sales. Company is Fayetteville.
2. Put that tax on the Fayetteville products (Customer Taxes).
3. If Little Rock uses a fiscal position on catering customers, create the Fayetteville fiscal position the same way and set it on the Fayetteville customer or on the quotation.

The invoice (Confirm, then Create Invoice) copies the order lines, including those taxes. The Charge button sends `amount_total` (tax included) to the Fayetteville Stripe key.

## Before the trial order

- Company switcher shows Fayetteville.
- The quotation has at least one order line with a unit price. A zero total cannot be charged.
- The Taxes column shows the Fayetteville tax you created.
- The Catering tab still has the package, guest counts, venue, and any dessert or tea quantities, then Compute Prep Sheet.
