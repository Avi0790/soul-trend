# Soul Trend

![tests](https://github.com/Avi0790/soul-trend/actions/workflows/tests.yml/badge.svg)

An online store for clothing and sunglasses, built with Django for customers in Nepal. Shoppers pick a size or color,
add items to a cart, and check out with cash on delivery, Khalti, or eSewa. Prices are in Nepali rupees, stock is
tracked per size, and staff run products, stock, delivery fees, sales and orders from the Django admin.

**Tools:** Python · Django 5.2 · SQLite · Khalti ePayment API · eSewa ePay v2 · WhiteNoise · Gunicorn · HTML/CSS

## Features

- **Catalog:** product grid with category filters and search, product pages with related items, images uploaded
  through the admin.
- **Sizes, colors and stock:** each product can have options (S/M/L/XL, colors, lens types) with their own stock.
  Sold-out options are crossed out, "Only 2 left" shows when stock is low, and the cart can never hold more than
  you have. Stock is taken when an order is placed (locked in the database, so two people can't buy the last one)
  and put back when an order is cancelled. Unpaid Khalti/eSewa orders release their stock after 60 minutes.
- **Cart:** stored in the session, so it works before signing in. Each size is its own line, sold-out items drop
  out with a note, and every change is a POST request so a link can't change someone's cart.
- **Accounts:** registration with Django's password rules, login that returns you to where you were (for example,
  checkout), and POST-only logout.
- **Checkout and orders:** login required. Each order and its items are saved to the database with the price at the
  time of purchase, so editing or deleting a product later doesn't change old orders. Shoppers see their own orders
  under My Orders and can cancel ones that haven't been paid or shipped.
- **Nepal checkout:** province, city, street and landmark, 10-digit Nepali mobile numbers, delivery fee by zone
  (inside or outside Kathmandu Valley, set in the admin), and prices shown as Rs. with Nepali grouping (Rs. 1,25,000).
- **Khalti and eSewa:** the customer pays on the wallet's own page. An order is only marked paid after the server
  asks Khalti (lookup API) or eSewa (signed response plus status API) directly and the amount matches, so editing
  the return link can't fake a payment. Without keys, the option is hidden.
- **Admin:** products with a size/stock table and one-click "add sizes XS to XXL", a sold-out / low-stock filter,
  delivery zones, promotions, and orders with "out for delivery", "delivered" and "cancel and restock" actions.

## Run it locally

Requires Python 3.12+.

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # optional: add Khalti / eSewa sandbox keys here
python manage.py migrate
python manage.py loaddata demo_products   # sample catalog (skip if your database already has products)
python manage.py createsuperuser          # for /admin/
python manage.py runserver
```

Open http://127.0.0.1:8000.

To try wallet payments in the sandboxes (no real money):

- **eSewa:** put `ESEWA_SECRET_KEY=8gBm/:&EnhH.1/q(` in `.env`. Pay with eSewa ID `9806800001`, password `Nepal@123`,
  token `123456`.
- **Khalti:** sign up at https://test-admin.khalti.com, copy the secret key into `KHALTI_SECRET_KEY`. Pay with
  Khalti ID `9800000000`, MPIN `1111`, OTP `987654`.

## Tests

```bash
python manage.py test
```

45 tests cover the catalog, cart and stock rules (including stock running out mid-checkout), Nepali phone
numbers and rupee formatting, delivery fees, users only seeing and cancelling their own orders, sales, and the
Khalti and eSewa flows (with the wallets mocked, so no keys or network are needed), including forged and
underpaid returns.

## Deploying on Render

- Build command: `./build.sh` (installs packages, collects static files, migrates, loads the sample catalog once)
- Start command: `gunicorn config.wsgi`
- Environment variables: `DEBUG=False`, `DJANGO_SECRET_KEY` (a long random string), `SERVE_MEDIA=True`, and
  the Khalti / eSewa keys and URLs from `.env.example`.

Render's free tier has no persistent disk, so the SQLite database and uploaded images reset on each deploy. For a
real store, move to PostgreSQL and cloud storage for images.

## Project layout

```
config/     settings and URL routing
main/       home and about pages, site layout (base.html)
accounts/   register, login, logout
store/      products, stock, cart, checkout, orders, Khalti/eSewa (payments.py), admin, tests
static/     CSS and logo
media/      product images
```

## Sales and promotions

- Put a product on sale in the admin by filling in **Original price** (the old price, shown crossed out) and setting **Price** to the sale price. The card then shows the discount badge, and the cart charges the sale price.
- Add a **Promotion** in the admin (title, subtitle, fine print, end time, and top-bar messages, one per line). While it is running, the site shows the gold announcement bar, a banner on the home page, and a countdown on the sale page.
- The sale page is at `/store/sale/`. It has category tiles, sorting (featured, biggest discount, price), and price and discount filters.
- To try it with demo data: `python manage.py start_demo_sale`. To put the prices back: `python manage.py start_demo_sale --undo` (this restores every product that has an original price).

## Before taking real orders

- Set each product's price in rupees and add its sizes and stock in the admin (select products, then the
  "Add sizes XS to XXL" or "Add a single One size option" action).
- Set your real delivery fees under **Delivery zones**. Rs. 100 and Rs. 200 are only starting values.
- Live Khalti and eSewa payments need a merchant account with each, which asks for business documents (KYC).
  Swap the sandbox keys and URLs in `.env` for the live ones they give you.
- Update the footer and About page with your real contact details.
