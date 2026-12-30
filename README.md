# Soul Trend

[Store setup and launch checks](docs/launch.md)

![tests](https://github.com/Avi0790/soul-trend/actions/workflows/tests.yml/badge.svg)

An online store for clothing and sunglasses, built with Django for customers in Nepal. Shoppers pick a size or color,
add items to a cart, and check out with cash on delivery, Khalti, or eSewa. Prices are in Nepali rupees, stock is
tracked per size, and staff run products, stock, delivery fees, sales and orders from the Django admin.

![The home page: 3D sunglasses filling the screen on a marigold background](docs/home.webp)

**Tools:** Python · Django 5.2 · PostgreSQL / SQLite · Khalti ePayment API · eSewa ePay v2 · Three.js · WhiteNoise · Gunicorn · HTML/CSS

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
  the return link can't fake a payment. The wallet is also asked before any unpaid order is cancelled, so a customer
  who pays and closes the tab keeps the order. Without keys, the option is hidden.
- **3D sunglasses:** the pair on the home page is modelled in code (`frontend/glasses.js`). Drag it or use the arrow keys
  to turn it, and switch the lens colour. It only draws when something changes, and a still picture shows on devices
  without WebGL or with data saver on.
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
python manage.py load_demo_catalog        # sample products (skipped if you already have some)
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

65 tests cover the catalog, cart and stock rules (including stock running out mid-checkout), Nepali phone
numbers and rupee formatting, delivery fees, users only seeing and cancelling their own orders, sales, and the
Khalti and eSewa flows (with the wallets mocked, so no keys or network are needed), including forged and
underpaid returns.

They also cover the security features below, and run on both SQLite and PostgreSQL in CI.

## Security

| Risk | What the site does |
|---|---|
| Password guessing | Five wrong passwords for an account from one address lock it there for 15 minutes, in the shop and the admin |
| Stolen admin password | Optional second step with an authenticator app: run `python manage.py admin_2fa <username>`, then set `ADMIN_REQUIRE_2FA=True` |
| Injected scripts | A Content Security Policy that only allows files from this site, with no inline scripts or styles |
| Faked payments | Orders are only marked paid after the wallet's own server confirms the amount |
| Overselling | Stock rows are locked during checkout, and one customer can have at most 5 open orders |
| Forgotten passwords | Emailed links that work once, for one hour, without revealing who has an account |
| Fake sign-ups | 10 sign-ups and 5 reset requests an hour per address |
| Eavesdropping | HTTPS redirect, HSTS and secure cookies when `DEBUG=False` |
| Harmful uploads | Product photos must be real JPG, PNG or WebP files under 5 MB |
| Outdated packages | CI fails on known vulnerabilities, and Dependabot opens weekly updates |

## Deploying on Render

- Build command: `./build.sh` (installs packages, collects static files, checks deployment settings)
- Start command: `python manage.py migrate --noinput && gunicorn config.wsgi`
- Environment variables: `DEBUG=False`, `DJANGO_SECRET_KEY` (a long random string), `SERVE_MEDIA=True`, and
  the Khalti / eSewa keys and URLs from `.env.example`.

Render's free tier has no persistent disk, so the SQLite database and uploaded images reset on each deploy. For a
real store, set `DATABASE_URL` to a PostgreSQL database and put images on a persistent disk or cloud storage.

Run `python manage.py check_payments` every 15 minutes as a scheduled job. It confirms wallet payments from customers who
never came back to the site, and puts unpaid stock back on sale.

## Project layout

```
config/     settings and URL routing
main/       home and about pages, site layout (base.html)
accounts/   register, login, logout
store/      products, stock, cart, checkout, orders, Khalti/eSewa (payments.py), admin, tests
static/     CSS, scripts, font and logo
frontend/   source of the 3D sunglasses (`npm install && npm run build` after changing it)
media/      product images
```

## Sales and promotions

- Put a product on sale in the admin by filling in **Original price** (the old price, shown crossed out) and setting **Price** to the sale price. The card then shows the discount badge, and the cart charges the sale price.
- Add a **Promotion** in the admin (title, subtitle, fine print, end time, and top-bar messages, one per line). While it is running, the site shows the gold announcement bar, a banner on the home page, and a countdown on the sale page.
- The sale page is at `/store/sale/`. It has category tiles, sorting (featured, biggest discount, price), and price and discount filters.
- To try it with demo data: `python manage.py start_demo_sale`. To put the prices back: `python manage.py start_demo_sale --undo` (this restores every product that has an original price).

## Before taking real orders

- Replace the sample products. Their names, prices, descriptions and pictures are made up.
- Move to PostgreSQL, set up the email settings (password resets need them) and turn on two-step sign-in for admins.
- Write your returns and privacy pages. You store names, phone numbers and addresses.
- Follow docs/launch.md before switching off demo mode.
- Set each product's price in rupees and add its sizes and stock in the admin (select products, then the
  "Add sizes XS to XXL" or "Add a single One size option" action).
- Set your real delivery fees under **Delivery zones**. Rs. 100 and Rs. 200 are only starting values.
- Live Khalti and eSewa payments need a merchant account with each, which asks for business documents (KYC).
  Swap the sandbox keys and URLs in `.env` for the live ones they give you.
- Set `SUPPORT_PHONE` and `SUPPORT_EMAIL`, and check the About page.
