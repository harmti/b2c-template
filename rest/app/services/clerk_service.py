"""
Clerk service for handling Clerk API interactions.
This module provides functions for sending invitation emails and other Clerk-related operations.
"""

import asyncio
import logging
from typing import Dict, Optional

from clerk_backend_api import Clerk
from clerk_backend_api.models import SDKError

from ..config import settings

logger = logging.getLogger(__name__)

# Initialize Clerk client
# Check if we're in a test environment
TESTING = settings.TESTING

if TESTING:
    logger.info("TESTING environment detected. Using mock Clerk client.")
    clerk_client = None
elif not settings.MOCK_CLERK_AUTH:
    try:
        clerk_client = Clerk(bearer_auth=settings.CLERK_SECRET_KEY)
        logger.info("Clerk client initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize Clerk client: {e}")
        clerk_client = None
else:
    logger.warning("MOCK_CLERK_AUTH is enabled. Using mock Clerk client.")
    clerk_client = None


async def send_invitation_email(
    email: str, company_name: str, invitation_token: str, inviter_name: str, redirect_url: Optional[str] = None
) -> Optional[Dict]:
    """
    Send an invitation email using Clerk's API.

    Args:
        email: The recipient's email address
        company_name: Legacy parameter (not used in B2C version)
        invitation_token: The internal token generated for this invitation
        inviter_name: The name of the user who sent the invitation
        redirect_url: Base URL for Clerk to redirect to (e.g., http://localhost:3000/accept-clerk-invitation).
                      Clerk will append its own ticket parameter to this.

    Returns:
        Dict containing the Clerk invitation response or None if failed
    """
    # Handle test/mock mode
    if TESTING or settings.MOCK_CLERK_AUTH:
        logger.info(f"MOCK/TEST MODE: Would send invitation email to {email}")
        return {"id": "mock_invitation_id", "status": "pending"}

    # Check if client is initialized
    if not clerk_client:
        logger.error("Clerk client not initialized. Cannot send invitation email.")
        return None

    result = None

    try:
        # Prepare the invitation request
        final_redirect_url = redirect_url
        metadata = {
            "company_name": company_name,
            "internal_invitation_token": invitation_token,
            "inviter_name": inviter_name,
        }

        logger.debug(
            f"Attempting to send invitation via Clerk. Email: {email}, "
            f"Clerk Redirect URL Base: {final_redirect_url}, Metadata: {metadata}"
        )

        invitation_request_payload = {"email_address": email, "public_metadata": metadata}
        if final_redirect_url:
            invitation_request_payload["redirect_url"] = final_redirect_url

        # Send the invitation
        invitation = await asyncio.to_thread(clerk_client.invitations.create, request=invitation_request_payload)

        logger.info(f"Invitation email sent to {email}")

        # Convert the Clerk SDK object to a dictionary for consistent handling
        if hasattr(invitation, "id"):
            result = {"id": invitation.id, "status": getattr(invitation, "status", "pending")}
        else:
            # Fallback: try to convert to dict if it has a dict method
            try:
                invitation_dict = invitation.to_dict() if hasattr(invitation, "to_dict") else dict(invitation)
                result = invitation_dict
            except Exception as convert_error:
                logger.error(f"Failed to convert Clerk invitation object to dict: {convert_error}")
                logger.error(f"Invitation object type: {type(invitation)}, attributes: {dir(invitation)}")
                result = None

    except SDKError as e:
        logger.error(f"Clerk SDK error when sending invitation: {e}")
        # Try to parse the error to see if it's a duplicate
        try:
            error_payload = e.response_json()
            if error_payload and isinstance(error_payload.get("errors"), list):
                for err_detail in error_payload["errors"]:
                    if err_detail.get("code") == "duplicate_record":
                        logger.warning(
                            f"Clerk reported duplicate invitation for {email}: {err_detail.get('long_message')}"
                        )
                        result = {"error": "duplicate_invitation", "message": err_detail.get("long_message")}
                        break
        except Exception as parse_exc:
            logger.error(f"Failed to parse Clerk SDKError details: {parse_exc}")

        # If no specific error was handled, result remains None

    except Exception as e:
        logger.error(f"Unexpected error when sending invitation email: {e}")
        result = None

    return result


async def revoke_clerk_invitation(clerk_invitation_id: str) -> bool:
    """
    Revoke a Clerk invitation by its ID.

    Args:
        clerk_invitation_id: The Clerk invitation ID to revoke

    Returns:
        bool: True if successfully revoked, False otherwise
    """
    if TESTING or settings.MOCK_CLERK_AUTH:
        logger.info(f"MOCK/TEST MODE: Would revoke Clerk invitation {clerk_invitation_id}")
        return True

    if not clerk_client:
        logger.error("Clerk client not initialized. Cannot revoke invitation.")
        return False

    try:
        logger.debug(f"Attempting to revoke Clerk invitation: {clerk_invitation_id}")

        # The SDK call is synchronous, so we run it in a thread to avoid blocking asyncio loop
        await asyncio.to_thread(clerk_client.invitations.revoke, invitation_id=clerk_invitation_id)

        logger.info(f"Successfully revoked Clerk invitation: {clerk_invitation_id}")
        return True

    except SDKError as e:
        logger.error(f"Clerk SDK error when revoking invitation {clerk_invitation_id}: {e}")
        # Check if it's already revoked or not found
        try:
            error_payload = e.response_json()
            if error_payload and isinstance(error_payload.get("errors"), list):
                for err_detail in error_payload["errors"]:
                    error_code = err_detail.get("code")
                    if error_code in ["resource_not_found", "invitation_already_revoked"]:
                        logger.warning(
                            f"Clerk invitation {clerk_invitation_id} was already revoked or not found: "
                            f"{err_detail.get('long_message')}"
                        )
                        return True  # Consider this a success since the goal is achieved
        except Exception as parse_exc:
            logger.error(f"Failed to parse Clerk SDKError details: {parse_exc}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error when revoking Clerk invitation {clerk_invitation_id}: {e}")
        return False
