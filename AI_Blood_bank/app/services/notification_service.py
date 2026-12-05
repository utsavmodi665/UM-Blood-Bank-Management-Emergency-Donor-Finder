from app.extensions import db
from app.models.notification import Notification


def notify(user_id, title, message, commit=False):
    if not user_id:
        return None
    note = Notification(user_id=user_id, title=title[:150], message=message, is_read=False)
    db.session.add(note)
    if commit:
        db.session.commit()
    return note
