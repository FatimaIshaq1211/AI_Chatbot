import database as db
import rag_engine

SAMPLE_ENTRIES = [
    (
        "What are your business hours?",
        "Our support team is available Monday to Saturday, 9 AM to 8 PM (PKT). "
        "You can reach us anytime through this chatbot, and a human agent will "
        "follow up on complex tickets during business hours.",
        "General",
    ),
    (
        "What is your refund policy?",
        "We offer a full refund within 30 days of purchase if the product is "
        "unused and in its original packaging. Refunds are processed back to "
        "the original payment method within 5-7 business days.",
        "Billing",
    ),
    (
        "How do I reset my password?",
        "Go to the login page and click 'Forgot Password'. Enter your registered "
        "email address and you will receive a reset link valid for 24 hours.",
        "Account",
    ),
    (
        "Do you offer international shipping?",
        "Yes, we ship to over 40 countries. International orders typically "
        "arrive within 7-14 business days, and shipping costs are calculated "
        "at checkout based on destination and package weight.",
        "Shipping",
    ),
    (
        "How can I contact a human agent?",
        "If our AI assistant can't resolve your issue, type 'talk to a human' "
        "in the chat, or email support@axorvian.com and our team will respond "
        "within one business day.",
        "General",
    ),
    (
        "What payment methods do you accept?",
        "We accept all major credit/debit cards (Visa, Mastercard), PayPal, "
        "and major mobile wallets. All payments are processed securely and "
        "we never store your full card number.",
        "Billing",
    ),
]


def main():
    db.init_db()
    admin = db.verify_user("admin", "Admin@123")
    admin_id = admin["id"] if admin else 1

    for title, content, category in SAMPLE_ENTRIES:
        entry_id = db.add_kb_entry(title, content, category, "manual", admin_id)
        n_chunks = rag_engine.upsert_kb_entry(entry_id, title, content, category)
        print(f"Added '{title}' ({category}) -> {n_chunks} chunk(s) indexed.")

    print(f"\nDone. Total indexed chunks in vector store: {rag_engine.kb_chunk_count()}")


if __name__ == "__main__":
    main()
