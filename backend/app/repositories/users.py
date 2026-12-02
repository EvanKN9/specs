"""User persistence operations."""

from sqlalchemy.orm import Session

from ..api.dependencies import CurrentUser
from ..models.user import User


class UserRepository:
    """Lazily persist users after their Supabase token has been verified."""

    def upsert_current_user(self, session: Session, current_user: CurrentUser) -> User:
        user = session.get(User, current_user.id)
        if user is None:
            user = User(id=current_user.id, email=current_user.email)
            session.add(user)
        elif current_user.email and user.email != current_user.email:
            user.email = current_user.email
        session.flush()
        return user
