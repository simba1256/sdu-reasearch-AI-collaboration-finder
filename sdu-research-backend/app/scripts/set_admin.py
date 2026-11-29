"""Grant or revoke administrator access for an existing account."""

import argparse

from app.db.session import SessionLocal
from app.repositories.users import find_by_email


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("--revoke", action="store_true")
    args = parser.parse_args()

    with SessionLocal() as db:
        user = find_by_email(db, args.email.strip().lower())
        if user is None:
            parser.error("No account found for this email.")
        user.is_admin = not args.revoke
        db.commit()
    print("Administrator access revoked." if args.revoke else "Administrator access granted.")


if __name__ == "__main__":
    main()
