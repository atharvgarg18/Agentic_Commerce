import httpx
import base64
import uuid
from backend.config import settings


def _razorpay_auth_header() -> str:
    """Basic auth header for Razorpay API."""
    token = base64.b64encode(
        f"{settings.RAZORPAY_KEY_ID}:{settings.RAZORPAY_KEY_SECRET}".encode()
    ).decode()
    return f"Basic {token}"


class RazorpayClient:
    BASE_URL = "https://api.razorpay.com/v1"

    def _headers(self) -> dict:
        return {
            "Authorization": _razorpay_auth_header(),
            "Content-Type": "application/json",
        }

    def create_payment_link(self, amount_paise: int, customer_name: str,
                            customer_email: str, customer_phone: str,
                            description: str, notes: dict = None) -> dict:
        payload = {
            "amount": amount_paise,
            "currency": "INR",
            "accept_partial": False,
            "description": description,
            "customer": {
                "name": customer_name,
                "email": customer_email,
                "contact": customer_phone,
            },
            "notify": {"sms": False, "email": False},
            "reminder_enable": False,
            "notes": notes or {},
        }
        r = httpx.post(f"{self.BASE_URL}/payment_links", json=payload,
                       headers=self._headers(), timeout=15)
        r.raise_for_status()
        return r.json()

    def get_payment_link(self, payment_link_id: str) -> dict:
        """Fetch payment link status — used for server-side verification."""
        r = httpx.get(f"{self.BASE_URL}/payment_links/{payment_link_id}",
                      headers=self._headers(), timeout=15)
        r.raise_for_status()
        return r.json()

    def get_payment(self, payment_id: str) -> dict:
        """Fetch individual payment details by pay_xxx ID."""
        r = httpx.get(f"{self.BASE_URL}/payments/{payment_id}",
                      headers=self._headers(), timeout=15)
        r.raise_for_status()
        return r.json()

    def create_order(self, amount_paise: int, currency: str = "INR",
                     notes: dict = None) -> dict:
        payload = {"amount": amount_paise, "currency": currency, "notes": notes or {}}
        r = httpx.post(f"{self.BASE_URL}/orders", json=payload,
                       headers=self._headers(), timeout=15)
        r.raise_for_status()
        return r.json()


class MockRazorpayClient:
    """Fallback when real API keys are not configured."""

    def create_payment_link(self, amount_paise: int, customer_name: str,
                            customer_email: str, customer_phone: str,
                            description: str, notes: dict = None) -> dict:
        fake_id = f"plink_MOCK_{uuid.uuid4().hex[:12].upper()}"
        return {
            "id": fake_id,
            "short_url": f"https://rzp.io/l/MOCK_{uuid.uuid4().hex[:8]}",
            "status": "created",
            "amount": amount_paise,
            "is_mock": True,
        }

    def get_payment_link(self, payment_link_id: str) -> dict:
        return {
            "id": payment_link_id, "status": "created",
            "is_mock": True, "payments": [],
        }

    def get_payment(self, payment_id: str) -> dict:
        return {"id": payment_id, "status": "created", "is_mock": True}

    def create_order(self, amount_paise: int, currency: str = "INR",
                     notes: dict = None) -> dict:
        return {
            "id": f"order_MOCK_{uuid.uuid4().hex[:14].upper()}",
            "amount": amount_paise, "currency": currency,
            "status": "created", "is_mock": True,
        }


def get_razorpay_client():
    """Returns real client if keys configured, otherwise mock."""
    if settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET:
        return RazorpayClient()
    return MockRazorpayClient()
