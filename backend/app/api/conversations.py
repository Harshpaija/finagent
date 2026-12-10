from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import Conversation, User
from app.schemas import ConversationCreate, ConversationDetail, ConversationOut
from app.services.conversation_service import get_owned

router = APIRouter(prefix="/conversations", tags=["conversations"])


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create(body: ConversationCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = Conversation(user_id=user.id, title=body.title or "New conversation")
    db.add(conv)
    db.commit()
    return conv


@router.get("", response_model=list[ConversationOut])
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc())).all()


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_owned(db, user.id, conversation_id)


@router.patch("/{conversation_id}", response_model=ConversationOut)
def rename(conversation_id: str, body: RenameRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = get_owned(db, user.id, conversation_id)
    conv.title = body.title
    db.commit()
    return conv


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(conversation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(get_owned(db, user.id, conversation_id))
    db.commit()
