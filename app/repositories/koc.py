from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import ChannelAccount, KocProfile


class KocRepository:
    def __init__(self, db: Session):
        self.db = db

    def find_channel_account(self, channel: str, external_sender_id: str) -> ChannelAccount | None:
        stmt = select(ChannelAccount).where(
            ChannelAccount.channel == channel,
            ChannelAccount.external_sender_id == external_sender_id,
        )
        return self.db.scalar(stmt)

    def create_placeholder_contact(
        self,
        channel: str,
        external_sender_id: str,
        display_name: str | None,
    ) -> tuple[KocProfile, ChannelAccount]:
        profile = KocProfile(
            display_name=display_name or f"{channel}:{external_sender_id}",
            placeholder=True,
        )
        self.db.add(profile)
        self.db.flush()
        account = ChannelAccount(
            koc_profile_id=profile.id,
            channel=channel,
            external_sender_id=external_sender_id,
            display_name=display_name,
        )
        self.db.add(account)
        self.db.flush()
        return profile, account

