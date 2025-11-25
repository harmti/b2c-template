import json
from typing import Any, Optional
from uuid import UUID

# from clerk_backend_api import Clerk # Import from clerk-backend-api
# from clerk_backend_api import models as clerk_models # Import models for errors
# Updated import strategy to handle different versions of clerk-backend-api
# The jwks_helpers module location has changed between versions
from fastapi import Depends, HTTPException, Request, status
from psycopg import AsyncConnection

from db_api.dbapi import User as DbUser

from ..config import settings
from ..db import user_queries
from ..dependencies.db import get_db_connection

# Initialize Clerk Client passing the secret key explicitly
# sdk = Clerk(bearer_auth=settings.CLERK_SECRET_KEY) # Deferred initialization or conditional SDK

# Import necessary Clerk modules dynamically if not in mock mode
if not settings.MOCK_CLERK_AUTH:
    # In clerk-backend-api 3.x, AuthenticateRequestOptions is in the main module
    from clerk_backend_api import AuthenticateRequestOptions, Clerk
    from clerk_backend_api import models as clerk_models

    sdk = Clerk(bearer_auth=settings.CLERK_SECRET_KEY)
else:
    # Define dummy classes for type hinting if needed, or use Any
    class AuthenticateRequestOptions:
        pass  # Dummy for type hint

    clerk_models = type("clerk_models", (), {"SDKError": type("SDKError", (Exception,), {})})()  # Dummy SDKError
    sdk = None  # No real SDK in mock mode


def _extract_email_details(source_data: Any, is_mock: bool) -> tuple[Optional[str], bool]:
    """Extracts email address and verification status from Clerk user data (real or mock)."""
    email_address = None
    email_is_verified = False

    if is_mock:
        # Mock mode: source_data is auth_state.payload (a dict)
        primary_email_id_from_claims = source_data.get("primary_email_address_id")
        email_addresses_from_claims = source_data.get("email_addresses", [])
        if primary_email_id_from_claims and email_addresses_from_claims:
            for email_claim in email_addresses_from_claims:
                if email_claim.get("id") == primary_email_id_from_claims:
                    email_address = email_claim.get("email_address")
                    verification_claim = email_claim.get("verification", {})
                    if verification_claim.get("status") == "verified":
                        email_is_verified = True
                    break
        else:
            email_address = source_data.get("email")  # Fallback
            if source_data.get("email_verified") is True:
                email_is_verified = True
    elif not is_mock:
        # Real SDK mode: source_data is clerk_user object
        if source_data.email_addresses and source_data.primary_email_address_id:
            primary_email_obj = next(
                (email for email in source_data.email_addresses if email.id == source_data.primary_email_address_id),
                None,
            )
            if primary_email_obj:
                email_address = primary_email_obj.email_address
                if primary_email_obj.verification and hasattr(primary_email_obj.verification, "status"):
                    email_is_verified = primary_email_obj.verification.status == "verified"

    return email_address, email_is_verified


async def get_authenticated_request_state(request: Request) -> Any:  # noqa: PLR0912, PLR0915
    """Verifies the request using Clerk SDK or mock logic and returns the auth state object."""
    path = request.url.path
    if path.endswith("/health") or path.endswith("/health/db"):
        # print(f"Skipping authentication for health check endpoint: {path}") # MODIFIED
        # Return a simple object that mimics an authenticated state for health checks
        # to avoid issues if later dependencies expect certain attributes.
        return type("AuthState", (), {"is_signed_in": True, "payload": {}, "reason": "health_check_skipped"})()

    if settings.MOCK_CLERK_AUTH:
        # print(f"MOCK_CLERK_AUTH: Processing request for path: {path}") # MODIFIED
        request_state = type("AuthState", (), {})()  # Simple object for mock state
        claims_json = request.headers.get("X-Test-Auth-User-Claims-Json")

        if not claims_json:
            request_state.is_signed_in = False
            request_state.reason = "MOCK_MODE: X-Test-Auth-User-Claims-Json header missing"
            request_state.payload = {}
            # print(f"MOCK SDK: Denying access, header missing. Path: {path}") # MODIFIED
            # Mimic HTTPException behavior for consistency if downstream code expects it for unauthenticated
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=request_state.reason,
                headers={"WWW-Authenticate": "Bearer"},
            )

        try:
            claims = json.loads(claims_json)
            request_state.is_signed_in = True
            request_state.payload = claims
            request_state.reason = "MOCK_MODE: Authenticated via X-Test-Auth-User-Claims-Json header"
            # print(f"MOCK SDK: Authenticated user {claims.get('sub')} via header. Path: {path}") # MODIFIED
            return request_state
        except json.JSONDecodeError as e:
            request_state.is_signed_in = False
            request_state.reason = f"MOCK_MODE: Invalid JSON in X-Test-Auth-User-Claims-Json header: {e}"
            request_state.payload = {}
            # print(f"MOCK SDK: Denying access, invalid JSON in header. Path: {path}") # MODIFIED
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,  # Or 400 for bad request due to malformed header
                detail=request_state.reason,
                headers={"WWW-Authenticate": "Bearer"},
            )
    else:
        # Real Clerk SDK authentication logic
        try:
            if sdk is None:  # Should not happen if logic is correct
                raise RuntimeError("Clerk SDK not initialized in non-mock mode.")

            request_state = sdk.authenticate_request(
                request,
                AuthenticateRequestOptions(
                    authorized_parties=[
                        "https://portal.arqe.io",  # Production portal
                        "https://arqe-portal-production.netlify.app",
                        "https://portal.arqe.dev",  # Staging portal
                        "https://arqe-portal-staging.netlify.app",
                    ],
                ),
            )

            if not request_state.is_signed_in:
                # print(f"REAL Authentication failed with reason: {request_state.reason} for path: {path}") # MODIFIED
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=f"Authentication failed: {request_state.reason}",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            getattr(request_state.payload, "sub", getattr(request_state.payload, "user_id", "unknown"))
            if hasattr(request_state.payload, "get") and callable(request_state.payload.get):
                request_state.payload.get("sub", request_state.payload.get("user_id", "unknown"))

            # print(f"REAL Authentication successful via authenticate_request for user: "
            #         f"{user_identifier} on path: {path}") # MODIFIED
            return request_state

        except clerk_models.SDKError as e:
            # print(f"REAL Clerk SDK authentication error: {type(e).__name__} - {e} for path: {path}") # MODIFIED
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Authentication error: {str(e)}",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except HTTPException:
            raise
        except Exception as e:
            f"REAL Unexpected Authentication error: {type(e).__name__} - {e}"
            # print(error_details) # MODIFIED
            # print(f"Failed REAL authentication for path: {path}") # MODIFIED
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not verify authentication credentials.",
                headers={"WWW-Authenticate": "Bearer"},
            )


async def get_current_active_user(
    conn: AsyncConnection = Depends(get_db_connection), auth_state: Any = Depends(get_authenticated_request_state)
) -> DbUser:
    """
    FastAPI dependency that uses the verified Clerk auth state (real or mock)
    to retrieve or create the corresponding user record from the database.
    Enriches the user record with details from Clerk.
    Returns the internal user object (DbUser dataclass).
    """
    # auth_state.payload is the dictionary of claims from Clerk's authenticate_request
    if not isinstance(auth_state.payload, dict):
        # print(f"Auth state payload is not a dictionary: {type(auth_state.payload)}") # MODIFIED
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Invalid authentication state format."
        )

    clerk_user_id = auth_state.payload.get("sub")  # 'sub' is the standard claim for user ID
    if not clerk_user_id:
        # As a fallback, check for 'user_id' if 'sub' is not present, though 'sub' is more standard from JWTs
        clerk_user_id = auth_state.payload.get("user_id")

    if not clerk_user_id:
        # print(f"Could not find user ID ('sub' or 'user_id') in auth_state payload: {auth_state.payload}") # MODIFIED
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Clerk user ID missing from token claims.")

    if settings.MOCK_CLERK_AUTH:
        # print(f"MOCK_CLERK_AUTH: get_current_active_user for Clerk ID: {clerk_user_id}. "
        #         f"Using payload directly from header.") # MODIFIED
        mock_user_first_name = auth_state.payload.get("first_name")
        mock_user_last_name = auth_state.payload.get("last_name")
        email_address, email_is_verified = _extract_email_details(auth_state.payload, is_mock=True)

        if not email_address:
            # print(f"WARNING: MOCK_MODE - Email address not found or derived for user {clerk_user_id} "
            #         f"from claims: {auth_state.payload}") # MODIFIED
            pass  # ADDED pass to fix IndentationError

        try:
            user = await user_queries.get_or_create_user(
                conn,
                clerk_id=clerk_user_id,
                first_name=mock_user_first_name,
                last_name=mock_user_last_name,
                email=email_address,
                email_verified=email_is_verified,
            )
            return user
        except Exception as e:  # Catch potential errors during DB interaction
            # print(f"MOCK_MODE: DB error for user {clerk_user_id}: {e}") # MODIFIED
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Mock mode DB error: {e}")
    else:
        # Real Clerk SDK logic to fetch user details
        try:
            # Ensure sdk is initialized
            if sdk is None:  # Should not happen
                raise RuntimeError("Clerk SDK not initialized in non-mock mode for get_current_active_user.")

            # print(f"REAL SDK: Fetching user details for Clerk ID: {clerk_user_id} from Clerk servers.") # MODIFIED
            clerk_user = sdk.users.get(user_id=clerk_user_id)

            if not clerk_user:
                # print(f"REAL SDK: Clerk user not found with ID: {clerk_user_id}") # MODIFIED
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail=f"User not found in Clerk with ID: {clerk_user_id}"
                )

            email_address, email_is_verified = _extract_email_details(clerk_user, is_mock=False)

            # Pass additional details to get_or_create_user
            user = await user_queries.get_or_create_user(
                conn,
                clerk_id=clerk_user_id,
                first_name=clerk_user.first_name,
                last_name=clerk_user.last_name,
                email=email_address,
                email_verified=email_is_verified,  # Pass the new field
            )
            return user
        except clerk_models.SDKError as e:
            # print(f"Clerk SDK Error when fetching user details: {type(e).__name__} - {e}") # MODIFIED
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,  # Or another appropriate error
                detail=f"Could not fetch user details from Clerk: {str(e)}",
            )
        except Exception:
            # print(f"User retrieval/creation error: {e}")  # Basic logging # MODIFIED
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Could not retrieve or create user."
            )


async def get_current_user_id(current_user: DbUser = Depends(get_current_active_user)) -> UUID:
    """
    FastAPI dependency that extracts just the UUID of the current authenticated user.
    This is useful when you only need the user ID for operations.
    """
    return current_user.id


# Note: CLERK_FRONTEND_API needs to be added to your settings/env variables.
# Example: CLERK_FRONTEND_API="your-instance-name.clerk.accounts.dev"
