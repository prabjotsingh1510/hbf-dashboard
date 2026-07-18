import sys

from app.integrations.shopify.config import ShopifyConfig
from app.integrations.shopify.dry_run import DryRunner
from app.integrations.shopify.endpoints import ShopifyEndpoints
from app.integrations.shopify.health import check_health
from app.integrations.shopify.paginator import parse_next_link


def main() -> int:
    print("====================================")
    print("SHOPIFY VERIFICATION PASS")
    print("====================================")

    try:
        # 1. Configuration Validation
        print("Checking Configuration... ", end="")
        config = ShopifyConfig()
        print("OK")

        # 2. Endpoint registry validation
        print("Checking Endpoints... ", end="")
        endpoints = ShopifyEndpoints(config.api_version)
        assert endpoints.orders
        assert endpoints.products
        print("OK")

        # 3. Pagination validation
        print("Checking Pagination... ", end="")
        # Simple validation to verify it loads without HTTP
        next_url = "https://dummy.myshopify.com/admin/api/2024-01/orders.json?page_info=123"
        paginator_check = parse_next_link(f'<{next_url}>; rel="next"')
        assert paginator_check == next_url
        print("OK")

        # 4. Mock payload validation & Dry Run execution
        print("Executing Dry Run... ", end="")
        runner = DryRunner(config)
        result = runner.run()
        print(f"OK (Processed {result.total_records()} mock records)")

        # 5. Health verification
        print("Checking Connector Health... ", end="")
        health = check_health(config)
        print(f"OK (Status: {health.status.value})")

        print("====================================")
        # Every read path checked out, but this command is a go-live readiness gate: anything short
        # of healthy (e.g. no access token yet) is "not ready", so don't claim success.
        if health.status.value == "healthy":
            print("VERIFICATION SUCCESS")
            print("====================================")
            return 0
        print(f"VERIFICATION INCOMPLETE (health: {health.status.value})")
        for warning in health.warnings:
            print(f"  - {warning}")
        for error in health.errors:
            print(f"  ! {error}")
        print("See docs/SHOPIFY_CHECKLIST.md before the first live sync.")
        print("====================================")
        return 1

    except Exception as e:
        print("FAILED")
        print(f"Error: {e}")
        print("====================================")
        print("VERIFICATION FAILED")
        print("====================================")
        return 1


if __name__ == "__main__":
    sys.exit(main())
