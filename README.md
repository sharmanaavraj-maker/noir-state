# DAVSO — GitHub Pages storefront

DAVSO is a static HTML/CSS/JavaScript storefront deployed from the repository root on the `main` branch with GitHub Pages. The existing dark editorial streetwear styling and the Home, Shop, Lookbook, About, Journal, and Contact pages are retained.

The site now uses Supabase for its shared public product catalogue and authenticated owner tools. It does **not** accept orders or payments: the cart is a local shopping aid and directs customers to Contact. Do not advertise checkout or collect order details until a secure order/payment service and final store policies are configured.

## Configure Supabase

1. Create a Supabase project and open **SQL Editor**.
2. Run [`supabase/migrations/20261202220000_storefront_security.sql`](./supabase/migrations/20261202220000_storefront_security.sql).
3. In Supabase **Authentication → Users**, create the owner user and complete email verification. Disable public sign-ups if they are not needed.
4. Add the owner’s verified email to the allowlist from the SQL Editor:

   ```sql
   insert into public.davso_owner_allowlist (email)
   values (lower('owner@example.com'));
   ```

   Use the real owner email instead of the example value. The dashboard checks the authenticated user against this allowlist; product changes and access to private tables are enforced again by RLS.
5. In Supabase **Project Settings → API**, copy the project URL and the **anon/public** key. Put those values in `supabase-config.js`:

   ```js
   window.DAVSO_CONFIG = {
     supabaseUrl: "https://YOUR_PROJECT.supabase.co",
     supabaseAnonKey: "YOUR_SUPABASE_ANON_KEY",
     contactEndpoint: ""
   };
   ```

   The anon key is designed for browser use and is not a secret. The SQL migration restricts what it can do. **Never** add the Supabase service-role key, database password, or other private credential to this file or any frontend file.
6. In Supabase **Authentication → URL Configuration**, set the Site URL to `https://sharmanaavraj-maker.github.io/noir-state/` and add that URL and `https://sharmanaavraj-maker.github.io/noir-state/owner-login.html` to the allowed redirect URLs.

`supabase-config.js` is the runtime configuration used by GitHub Pages. `.env.example` documents the same placeholder values for local tooling; GitHub Pages does not inject `.env` files into static sites. Do not place real secrets in `.env.example`.

## Configure the contact form

The contact form submits a JSON `POST` to the HTTPS endpoint in `DAVSO_CONFIG.contactEndpoint`. Create a form with a reputable provider such as Formspree and enter its endpoint in `supabase-config.js`. Until then the form explains that submissions are not configured and sends no customer details. Contact data is never added to the URL.

## Owner access and data protection

- Open `owner-login.html` directly; there is intentionally no public navigation link to owner tools.
- Sign in with the verified Supabase Auth owner account on the allowlist.
- `admin.html` redirects unauthenticated/non-owner sessions to the sign-in page. This is only a usability guard; the database RLS policies are the security boundary.
- Public requests can read published `products` only. Drafts and product writes require the allowlisted owner.
- Manufacturer assignments and the manufacturer, order, order-item, and payment tables are private to the allowlisted owner. They are in separate tables so manufacturer IDs/contact information are not included in public product responses.
- Use only the anon/public key in the frontend. Never use a service-role key in GitHub Pages.

## Product management

The owner dashboard supports create, edit, publish/unpublish, archive, and delete operations. Images are referenced by HTTPS URL (the current project does not include private image storage). Product sizes, colours, category, stock, price, currency, and visibility are stored in Supabase. Products with zero stock are shown as out of stock. Public visitors can filter by published category and sort by newest or price.

The order/manufacturer tables are protected schema foundations; this storefront does not yet create orders, handle payment verification, or route fulfillment. No demo product, price, manufacturer, or customer data is seeded.

## Local preview and deployment

For a local static preview, use VS Code Live Server or another static file server from the repository root. Configure Supabase Auth redirect URLs for localhost if testing owner login locally.

GitHub Pages is already set to deploy the `main` branch root. Commit and push the static files and database migration to publish the frontend. Supabase setup, owner allowlisting, and contact provider setup are separate steps and are not performed by the GitHub Pages deployment.

## Pre-launch checklist

- Apply the SQL migration and verify RLS using both an anonymous session and an allowlisted owner.
- Configure and verify the owner’s email and Auth redirect URLs.
- Configure the contact form endpoint and test both success and failure states.
- Replace draft store information in `policies.html` with approved sizing, shipping, returns/refunds, and privacy terms.
- Configure an order backend, inventory-safe checkout, payment provider, and fulfillment notifications before accepting orders. The current cart explicitly does not take payment.
