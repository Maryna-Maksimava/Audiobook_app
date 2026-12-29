"""Answer shapes of `library` (web-api.md §4). They are also the OpenAPI schemas of the service."""
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Emotion = Literal["neutral", "joy", "sadness", "surprise", "fear", "anger"]


class Failure(BaseModel):
    """Why a book failed. `code` is mapped to a Russian text by the web app."""
    stage: str | None = Field(None, description="job kind that failed: extract, analyse or annotate")
    code: str = Field(description="no_text_layer, bad_file, type_not_supported, lease_expired, internal")
    attempts: int | None = Field(None, description="attempts used; 1 for errors that cannot pass on a retry")


class Progress(BaseModel):
    chapters: int = Field(description="chapters found by extraction; 0 until then")
    chapters_annotated: int = Field(description="chapters whose sentences are stored")
    segments: int = Field(description="sentences stored so far")
    segments_ready: int = Field(description="sentences with audio (0 until the tts worker exists)")
    segments_failed: int = Field(description="sentences whose synthesis failed 3 times")


class Voices(BaseModel):
    narrator: int = Field(description="voice id from GET /voices")
    dialogue: int | None = Field(None, description="voice for dialogue lines; null = the narrator reads them")
    emotions: bool = Field(True, description="pass the emotion of each sentence to voices that follow it")


class VoicesIn(Voices):
    """PUT /books/{id}/voices."""
    from_segment: uuid.UUID | None = Field(
        None, description="voice switch: re-voice from this sentence on; null = the whole book")


class Voice(BaseModel):
    id: int
    name: str
    model: str = Field(description="TTS model code")
    voice_class: Literal["standard", "expressive"] = Field(alias="class", serialization_alias="class",
                                                         description="standard = fast, expressive = emotional")
    languages: list[Literal["ru", "en"]]
    emotions: bool = Field(description="the voice follows emotion hints")
    sample_url: str | None = Field(None, description="5 s preview; null until made")


class Credit(BaseModel):
    name: str
    role: str
    licence: str
    attribution: str


class Position(BaseModel):
    chapter: int
    segment_id: uuid.UUID
    offset_ms: int
    updated_at: datetime = Field(description="when it was saved; the library's \"Продолжить\" card shows the latest")


class PositionIn(BaseModel):
    segment_id: uuid.UUID = Field(description="the sentence the user is at")
    offset_ms: int = Field(0, ge=0, description="time inside that sentence's audio")


class Wanted(BaseModel):
    segment_id: uuid.UUID = Field(description="voice this sentence first")


class Book(BaseModel):
    id: uuid.UUID
    title: str
    file_type: Literal["pdf", "epub", "docx"]
    file_size: int = Field(description="bytes")
    status: Literal["uploaded", "extracting", "ready", "failed"]
    language: Literal["ru", "en"] | None = None
    created_at: datetime
    version: int = Field(description="change counter; the ETag of the book answers")
    progress: Progress
    voices: Voices | None = Field(None, description="null until the user chose the voices (D27)")
    position: Position | None = Field(None, description="where the user stopped; null until saved")
    failure: Failure | None = None


class ChapterSummary(BaseModel):
    position: int = Field(description="0, 1, …; used in /books/{id}/chapters/{position}")
    title: str
    first_line: str | None = Field(None, description="first sentence that is not the title")
    text_ready: bool
    segments: int
    segments_ready: int
    segments_failed: int
    duration_ms: int | None = Field(None, description="sum of the audio durations, when every sentence has audio")


class BookDetail(Book):
    chapters: list[ChapterSummary]


class Audio(BaseModel):
    url: str
    duration_ms: int


class Segment(BaseModel):
    """One sentence."""
    id: uuid.UUID
    position: int = Field(description="inside the chapter, from 0")
    paragraph: int = Field(description="paragraph number inside the chapter")
    text: str
    is_dialogue: bool
    emotion: Emotion | None = None
    audio: Audio | None = Field(None, description="null while the sentence waits for synthesis")
    failed: bool = Field(False, description="synthesis failed 3 times; the player skips it")


class Chapter(BaseModel):
    position: int
    title: str
    text_ready: bool
    segments: list[Segment]


class Error(BaseModel):
    detail: str
