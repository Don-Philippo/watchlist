import os
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "sqlite:///./local.db")
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


engine = create_engine(_database_url(), pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Item(Base):
    __tablename__ = "watchlist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

    # Stammdaten (TMDb)
    title: Mapped[str] = mapped_column(String(300))
    original_title: Mapped[str | None] = mapped_column(String(300))
    media_type: Mapped[str] = mapped_column(String(10))  # 'movie' | 'tv'
    year: Mapped[str | None] = mapped_column(String(4))
    tmdb_id: Mapped[int] = mapped_column(Integer)
    imdb_id: Mapped[str | None] = mapped_column(String(20))
    trailer_url: Mapped[str | None] = mapped_column(String(300))
    poster_path: Mapped[str | None] = mapped_column(String(200))
    overview: Mapped[str | None] = mapped_column(Text)
    genres: Mapped[list | None] = mapped_column(JSON, default=list)
    credits: Mapped[str | None] = mapped_column(Text)  # Regie/Creator + Hauptcast
    tags: Mapped[list | None] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="open")  # 'open' | 'completed'
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Notizen
    rating: Mapped[int | None] = mapped_column(Integer)  # 1–10
    highlight: Mapped[str | None] = mapped_column(Text)
    not_liked: Mapped[str | None] = mapped_column(Text)
    personal_notes: Mapped[str | None] = mapped_column(Text)

    # Review
    review_title: Mapped[str | None] = mapped_column(String(300))
    review_html: Mapped[str | None] = mapped_column(Text)
    review_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    wp_post_id: Mapped[int | None] = mapped_column(Integer)
    wp_edit_url: Mapped[str | None] = mapped_column(String(500))
    wp_error: Mapped[str | None] = mapped_column(Text)

    @property
    def imdb_url(self) -> str | None:
        return f"https://www.imdb.com/title/{self.imdb_id}/" if self.imdb_id else None

    @property
    def poster_url(self) -> str | None:
        return f"https://image.tmdb.org/t/p/w342{self.poster_path}" if self.poster_path else None

    @property
    def tmdb_url(self) -> str:
        return f"https://www.themoviedb.org/{self.media_type}/{self.tmdb_id}"


def init_db() -> None:
    Base.metadata.create_all(engine)
