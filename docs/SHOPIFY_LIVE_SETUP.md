# Shopify Live Setup

This guide details how to obtain the necessary credentials to connect Dabble Analytics to a live Shopify store for the first time.

## Obtaining Credentials

To authenticate against the Shopify Admin API, you need a Custom App token.

1. **Log in to Shopify Admin**: Navigate to your store (e.g., `https://your-store.myshopify.com/admin`).
2. **Go to Apps and Sales Channels**: In the settings menu, click on "Apps and sales channels".
3. **Develop Apps**: Click on "Develop apps" (you may need to enable custom app development if it's your first time).
4. **Create an App**: Click "Create an app". Name it "Dabble Analytics".
5. **Configure API Scopes**: Click on "Configure Admin API scopes".
    - Grant `read_orders`
    - Grant `read_products`
    - Grant `read_customers`
    - Grant `read_inventory`
    - Ensure you only grant `read` access. Do not grant `write` access.
6. **Install App**: Click "Install app".
7. **Reveal Token**: Shopify will show you the `Admin API access token` **only once**. Copy this token immediately.

## Configuration (.env)

Open `backend/.env` (copy from `.env.example` if you haven't) and set the following variables:

```env
# The name of your store as it appears in the myshopify URL
SHOPIFY_STORE=your-store

# The Admin API access token obtained in the steps above (starts with shpat_)
SHOPIFY_ACCESS_TOKEN=shpat_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

# Ensure this matches the version configured in your Custom App (e.g., 2024-01)
SHOPIFY_API_VERSION=2024-01
```

> [!CAUTION]
> **Never commit credentials.** The `.env` file is in `.gitignore` to prevent accidental leaks. Never store the `SHOPIFY_ACCESS_TOKEN` directly in the source code or inside tracking documents.

## Performing the First Sync

Once configured, verify your connection using the CLI utilities before doing a live pull.

1. **Verify Config**: Run `python -m app.integrations.shopify.verify` from the `backend/` directory.
   It exits `0` only when connector health is `healthy`; before a token is configured it reports
   `VERIFICATION INCOMPLETE` and exits `1`, which is the expected "not ready yet" state.
2. **Dry Run**: Run `python scripts/shopify_dry_run.py` to check the read pathways against bundled mock
   payloads without network requests. (Use the script rather than
   `python -m app.integrations.shopify.dry_run`, which emits a `RuntimeWarning` because the package
   `__init__` already imports the module.)
3. **First Sync**: Only the **orders** pipeline exists today (`ShopifyOrdersJob`), and there is not yet
   a connector or orchestrator entry point — `ShopifyOrchestrator.run_full` / `run_incremental` /
   `resume` are still reserved, so a sync must currently be driven by constructing the job directly.
   The remaining entities and the orchestrator land in Milestone 5C; see [ROADMAP.md](ROADMAP.md).

## Common Failures

- **HTTP 401 Unauthorized**: Invalid `SHOPIFY_ACCESS_TOKEN` or `SHOPIFY_STORE`. Double-check `.env`.
- **HTTP 403 Forbidden**: Token is valid but missing required API scopes (e.g., trying to read refunds without `read_orders`).
- **HTTP 404 Not Found**: Incorrect `SHOPIFY_API_VERSION` or trying to access a non-existent resource.

## Rate Limiting

Shopify uses a leaky bucket algorithm for GraphQL and REST.
The Integration SDK automatically manages rate limits. If a `HTTP 429 Too Many Requests` is encountered, the client will automatically back off and retry. Monitor the `Retries` metric in the CLI output to track rate-limit health.

## Rotating Tokens

If your token is compromised:
1. Go to your Custom App in Shopify Admin.
2. Click "Uninstall app" to immediately revoke the current token.
3. Reinstall the app to generate a new token.
4. Update `SHOPIFY_ACCESS_TOKEN` in your `.env`.
5. Restart the backend service to pick up the new configuration.
