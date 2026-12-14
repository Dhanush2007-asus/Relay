"""Shared configuration, taxonomy, and team ownership mappings."""

FRICTION_CATEGORIES = [
    "Unclear Product Info",
    "Delivery Uncertainty",
    "Payment Failure",
    "Poor Recommendations",
    "Post-Purchase Concern",
    "Healthy Journey",
]

FRICTION_METADATA = {
    "Unclear Product Info": {
        "owning_team": "Product",
        "secondary_team": "Customer Service",
        "color": "#f59e0b",
        "short_label": "Product Info",
        "description": "Customers struggle with missing specifications, sizing ambiguity, or compatibility questions.",
        "avg_recovery_lift": 0.34,
    },
    "Delivery Uncertainty": {
        "owning_team": "Operations",
        "secondary_team": "Marketing",
        "color": "#3b82f6",
        "short_label": "Delivery ETA",
        "description": "Unexpected shipping costs, unclear delivery dates, or SLA delays trigger checkout drop-offs.",
        "avg_recovery_lift": 0.41,
    },
    "Payment Failure": {
        "owning_team": "Payments",
        "secondary_team": "Customer Service",
        "color": "#ef4444",
        "short_label": "Payment Error",
        "description": "Gateway timeouts, 3DS challenges, card declines, or retry loops block transaction completion.",
        "avg_recovery_lift": 0.56,
    },
    "Poor Recommendations": {
        "owning_team": "Marketing",
        "secondary_team": "Product",
        "color": "#a855f7",
        "short_label": "Recommendations",
        "description": "Irrelevant cross-sells, out-of-stock variants, or mismatched price tiers cause rapid bounces.",
        "avg_recovery_lift": 0.28,
    },
    "Post-Purchase Concern": {
        "owning_team": "Customer Service",
        "secondary_team": "Operations",
        "color": "#ec4899",
        "short_label": "Post-Purchase",
        "description": "Order tracking anxiety, carrier delays, or return policy confusion drive support tickets and churn.",
        "avg_recovery_lift": 0.48,
    },
    "Healthy Journey": {
        "owning_team": "None",
        "secondary_team": "None",
        "color": "#10b981",
        "short_label": "Healthy",
        "description": "Smooth customer journey with low abandonment risk and successful conversion or satisfaction.",
        "avg_recovery_lift": 0.0,
    },
}

ANONYMIZATION_SALT = "journey-friction-assistant-v1-salt"
SESSION_TIMEOUT_MINUTES = 30
