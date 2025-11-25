import json
from typing import Any, Dict, Optional


def create_mock_user_claims_header(
    user_id: str,
    first_name: Optional[str] = "Test",
    last_name: Optional[str] = "User",
    email_address: Optional[str] = "test.user@example.com",
    email_verified: bool = True,
    public_metadata: Optional[Dict[str, Any]] = None,
    private_metadata: Optional[
        Dict[str, Any]
    ] = None,  # Added for completeness, might not be used by get_or_create_user
    unsafe_metadata: Optional[Dict[str, Any]] = None,  # Added for completeness
) -> Dict[str, str]:
    """
    Creates the HTTP header required for mock authentication in system tests.

    This function constructs a claims object that simulates the payload received
    from Clerk after successful authentication. The structure of this claims object
    is designed to be compatible with what the modified
    `rest/app/dependencies/auth.py::get_current_active_user` (in mock mode)
    expects to pass to `rest/app/db/user_queries.py::get_or_create_user`.

    Args:
        user_id: The Clerk user ID (e.g., "user_2fmN1OR4hN2ZkFpZ6xQ8E0S3j9d").
        first_name: User's first name.
        last_name: User's last name.
        email_address: The primary email address for the user.
        email_verified: Whether the primary email is verified.
        public_metadata: Clerk's public_metadata field (e.g., {"roles": ["admin"]}).
                         This is often used for custom application roles.
        private_metadata: Clerk's private_metadata field.
        unsafe_metadata: Clerk's unsafe_metadata field.

    Returns:
        A dictionary containing the 'X-Test-Auth-User-Claims-Json' header
        with the JSON stringified claims.
    """
    if public_metadata is None:
        public_metadata = {}  # Default to empty dict if not provided

    # The claims structure should align with what Clerk provides and what
    # get_or_create_user expects. Specifically, email_addresses is an array
    # of objects, and we need to identify the primary one.
    # The `sub` claim is often used for the user_id.
    # `sid` is session id, can be a dummy one for tests.
    claims = {
        "sub": user_id,  # Subject, typically the user_id
        "sid": f"sess_test_{user_id}",  # Mock session ID
        "iss": "https://clerk.dev",  # Issuer, can be a dummy value
        "iat": 1678886400,  # Issued at, dummy timestamp
        "exp": 2678886400,  # Expiration, dummy timestamp (far future)
        "jti": f"jti_test_{user_id}",  # JWT ID, dummy value
        "first_name": first_name,
        "last_name": last_name,
        "email_addresses": [
            {
                "id": f"idn_email_{user_id}",  # Dummy email ID
                "email_address": email_address,
                "verification": {  # Adjusted structure
                    "status": "verified" if email_verified else "unverified",
                    # Other potential verification fields: strategy, attempts, expire_at
                },
                "primary": True,  # Assuming this is the primary email
                # Other potential fields: created_at, updated_at, linked_to
            }
        ]
        if email_address
        else [],  # Handle case where no email is provided
        "primary_email_address_id": f"idn_email_{user_id}" if email_address else None,
        "primary_phone_number_id": None,  # Assuming no phone for now
        "phone_numbers": [],
        "web3_wallets": [],
        "external_accounts": [],
        "organization_memberships": [],  # Assuming no orgs for now
        "public_metadata": public_metadata or {},
        "private_metadata": private_metadata or {},
        "unsafe_metadata": unsafe_metadata or {},
        # Potentially other fields depending on get_or_create_user needs:
        # "username": None,
        # "profile_image_url": None,
        # "created_at": 1678886400,
        # "updated_at": 1678886400,
        # "last_sign_in_at": 1678886400,
    }

    # Filter out None values from the top-level claims to keep it clean
    # and closer to real Clerk payloads which might omit null fields.
    # However, email_addresses and other list/dict fields should be present even if empty.
    final_claims = {
        k: v
        for k, v in claims.items()
        if v is not None
        or k
        in [
            "email_addresses",
            "phone_numbers",
            "web3_wallets",
            "external_accounts",
            "organization_memberships",
            "public_metadata",
            "private_metadata",
            "unsafe_metadata",
        ]
    }

    return {"X-Test-Auth-User-Claims-Json": json.dumps(final_claims)}


# Example Usage (can be removed or kept for testing the helper):
if __name__ == "__main__":
    # Example 1: Basic user
    basic_user_header = create_mock_user_claims_header(
        user_id="user_basic_123", first_name="Basic", last_name="User", email_address="basic.user@example.com"
    )
    print("Basic User Header:", json.dumps(basic_user_header, indent=2))

    # Example 2: User with custom roles in public_metadata
    admin_user_header = create_mock_user_claims_header(
        user_id="user_admin_456",
        first_name="Admin",
        last_name="Istrator",
        email_address="admin@example.com",
        public_metadata={"roles": ["admin", "editor"], "department_id": "DPT001"},
    )
    print("\nAdmin User Header:", json.dumps(admin_user_header, indent=2))

    # Example 3: User with no explicit names (should use defaults)
    default_name_header = create_mock_user_claims_header(
        user_id="user_default_789", email_address="default.names@example.com"
    )
    print("\nDefault Name User Header:", json.dumps(default_name_header, indent=2))

    # Example 4: User with no email (careful, get_or_create_user might require it)
    # This depends on how get_or_create_user handles missing email.
    # For Clerk, email_addresses would likely be an empty list.
    # The function currently assumes an email is provided.
    # To test without email, you might need to adjust the helper or pass email_address=None
    # and handle that case inside the helper if primary_email_address_id is mandatory.

    # Adjusted for no email:
    no_email_user_header = create_mock_user_claims_header(
        user_id="user_no_email_000",
        first_name="No",
        last_name="Email",
        email_address=None,  # Test with no email
    )
    print("\nNo Email User Header:", json.dumps(no_email_user_header, indent=2))

    # Example 5: Minimal user
    minimal_user_header = create_mock_user_claims_header(user_id="user_minimal_xyz")
    print("\nMinimal User Header:", json.dumps(minimal_user_header, indent=2))
