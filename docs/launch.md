# Launch Soul Trend in Nepal

## Trial run
Use a separate database, demo credentials and fictional addresses. Never put merchant secrets in Git or chat. Install requirements, migrate, then run `python manage.py load_demo_catalog` only on a test database. Run `python manage.py test`. Browse /store/, save a product, filter sizes and order a variant. Saved items live in the browser session. Check quantity, delivery charge, cancellation and stock restoration in /admin/.

## Hosting
Review render.yaml and the price before creating a Render Blueprint. It uses paid web, database and disk resources. No automatic deploys. Select the reviewed branch, start with the generated HTTPS address, and confirm host and CSRF settings. The build only collects static files and checks settings. The start command applies migrations. Use a fresh production database, persistent media, tested backups and restore procedures. Keep test customer data and test payment IDs out of production.

Run `python manage.py createsuperuser`, enroll via `python manage.py admin_2fa USERNAME`, verify access, then set ADMIN_REQUIRE_2FA=True. Configure SMTP for password resets, support email and phone, delivery zones, actual fees and time estimates. Add categories, product photos, prices in NPR and variant stock. Publish accurate shipping, returns, privacy and contact terms before inviting customers. Review location restrictions, delivery charges, refunds and account recovery. Verify proxy headers, HTTPS redirects, secure cookies and `python manage.py check --deploy`.

## Provider checks
Use secrets in the host dashboard. Keep DEBUG=False on hosted instances. For testing keep DEMO_STORE=True and LIVE_PAYMENTS=False. Only enable providers approved for your business.

- Khalti uses KHALTI_SECRET_KEY and KHALTI_API_URL. See [Khalti](https://docs.khalti.com/khalti-epayment/). Return path /store/payments/khalti/return/.
- eSewa uses ESEWA_SECRET_KEY, ESEWA_PRODUCT_CODE, ESEWA_FORM_URL and ESEWA_STATUS_URL. Confirm merchant settings against [ePay](https://developer.esewa.com.np/pages/Epay-V2). Return path /store/payments/esewa/return/.
- Stripe is optional and requires eligible merchant onboarding and NPR card support. Use STRIPE_SECRET_KEY and STRIPE_WEBHOOK_SECRET from the same environment. Register the HTTPS endpoint /store/payments/stripe/webhook/ for checkout.session.completed and checkout.session.expired. Check delivery in the Stripe Dashboard. Never collect card numbers in this app.
- Schedule `python manage.py check_payments` every 15 minutes using the same database, merchant settings and code. Alert on stale orders and reconcile the provider ledger before shipping. Never ship on browser redirects alone. Process refunds at the provider and record them separately. A cancelled order with a transaction ID requires manual review.

Test success, decline, closed tab, expired checkout, repeated callbacks, missing stock and cancellation for each provider. Review dependency alerts, resolve outstanding launch issues and confirm PostgreSQL tests. For real orders set DEMO_STORE=False. For COD only leave keys empty. For online payments switch to production keys and URLs from the merchants and set LIVE_PAYMENTS=True in the same release. Test a controlled purchase and refund with the owner's approval before advertising. If anything fails, stop new checkout traffic and reconcile outstanding payments before reversing any deployment.
