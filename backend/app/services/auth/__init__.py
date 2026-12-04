"""Accounts, credits and payments (subscription.md).

One package per concern so a route imports the thing it needs and nothing
else: credentials, the credit ledger, the catalogue and purchases are
independent of each other except where they must be.
"""
