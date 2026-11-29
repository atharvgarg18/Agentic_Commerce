def execute_mock_upsell(customer, product, db) -> dict:
    return {
        "status": "executed",
        "is_simulated": True,
        "message": f"Simulated upsell sent to {customer.email} for product {product.id if product else 'N/A'}"
    }

def execute_mock_reengagement(customer, db) -> dict:
    return {
        "status": "executed",
        "is_simulated": True,
        "message": f"Simulated re-engagement email sent to {customer.email}"
    }
