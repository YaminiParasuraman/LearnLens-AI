import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.models import Video, VideoFrame
from app.services.embedding_service import EMBEDDING_DIMENSION, deserialize_embedding
from app.services.rag_service import rag_service


def _vector(value=1.0, offset=0):
    vector = [0.0] * EMBEDDING_DIMENSION
    vector[offset] = value
    return vector


class RagFrameIndexingTests(unittest.TestCase):
    def test_ocr_only_frame_is_indexed_and_retrievable_without_rewriting_text(self):
        with tempfile.TemporaryDirectory(prefix="rag-ocr-frame-test-") as temp_dir:
            database_path = Path(temp_dir) / "test.sqlite"
            engine = create_engine(f"sqlite:///{database_path}")
            Base.metadata.create_all(engine)
            db = sessionmaker(bind=engine, autoflush=False)()
            frame_path = Path(temp_dir) / "frame_0001.jpg"
            frame_path.write_bytes(b"test frame")
            exact_ocr_text = "x = 10\n!=\nhttps://example.com/a_b?x=10&y=20"
            video = Video(
                title="OCR retrieval test",
                filename="video.mp4",
                file_path=str(Path(temp_dir) / "video.mp4"),
                file_size=1,
                mime_type="video/mp4",
            )
            db.add(video)
            db.flush()
            frame = VideoFrame(
                video_id=video.id,
                frame_index=1,
                timestamp=5,
                timestamp_formatted="00:05",
                filename=frame_path.name,
                file_path=str(frame_path),
                ocr_text=exact_ocr_text,
            )
            db.add(frame)
            db.commit()
            frame_id = frame.id
            embedded_texts = []

            def capture_embeddings(texts):
                embedded_texts.extend(texts)
                return [_vector() for _ in texts]

            frames_root_patch = patch(
                "app.services.rag_service.settings.FRAMES_DIR",
                temp_dir,
            )
            frames_root_patch.start()
            try:
                with patch(
                    "app.services.rag_service.embedding_service.generate_embeddings",
                    side_effect=capture_embeddings,
                ):
                    indexed_frames = rag_service.index_video_frames(video.id, db)

                db.refresh(frame)
                self.assertEqual(frame.ocr_text, exact_ocr_text)
                self.assertEqual(
                    frame.visual_description,
                    "Educational slide text: x = 10 != https://example.com/a_b?x=10&y=20",
                )
                self.assertEqual(
                    embedded_texts,
                    [
                        "Visual description: "
                        "Educational slide text: x = 10 != https://example.com/a_b?x=10&y=20\n"
                        "Educational slide text: x = 10\n!=\n"
                        "https://example.com/a_b?x=10&y=20"
                    ],
                )
                self.assertIsNotNone(
                    deserialize_embedding(frame.embedding, embedded_texts[0])
                )
                self.assertEqual(indexed_frames[0].id, frame_id)

                with patch(
                    "app.services.rag_service.embedding_service.generate_embeddings",
                    return_value=[_vector()],
                ):
                    retrieved_frames = rag_service.retrieve_relevant_frames(
                        video.id,
                        "What code is shown?",
                        db=db,
                        threshold=0.5,
                    )

                self.assertEqual(len(retrieved_frames), 1)
                self.assertEqual(retrieved_frames[0]["frame_id"], frame_id)
                self.assertEqual(retrieved_frames[0]["ocr_text"], exact_ocr_text)
                self.assertEqual(
                    retrieved_frames[0]["visual_description"],
                    "Educational slide text: x = 10 != https://example.com/a_b?x=10&y=20",
                )
            finally:
                frames_root_patch.stop()
                db.close()
                engine.dispose()

    def test_existing_ocr_and_description_are_retrievable_without_an_image_file(self):
        with tempfile.TemporaryDirectory(prefix="rag-missing-frame-image-test-") as temp_dir:
            database_path = Path(temp_dir) / "test.sqlite"
            engine = create_engine(f"sqlite:///{database_path}")
            Base.metadata.create_all(engine)
            db = sessionmaker(bind=engine, autoflush=False)()
            video = Video(
                title="Missing image retrieval test",
                filename="video.mp4",
                file_path=str(Path(temp_dir) / "video.mp4"),
                file_size=1,
                mime_type="video/mp4",
            )
            db.add(video)
            db.flush()
            frame = VideoFrame(
                video_id=video.id,
                frame_index=1,
                timestamp=5,
                timestamp_formatted="00:05",
                filename="missing.jpg",
                file_path=str(Path(temp_dir) / "missing.jpg"),
                ocr_text="Binary search halves the sorted list.",
                visual_description="A diagram shows the binary search process.",
                description_status="failed",
                embedding_status="pending",
            )
            db.add(frame)
            db.commit()
            frame_id = frame.id
            embedded_texts = []

            def capture_embeddings(texts):
                embedded_texts.extend(texts)
                return [_vector() for _ in texts]

            try:
                with patch(
                    "app.services.rag_service.embedding_service.generate_embeddings",
                    side_effect=capture_embeddings,
                ):
                    retrieved = rag_service.retrieve_relevant_frames(
                        video.id,
                        "binary search",
                        top_k=1,
                        db=db,
                        threshold=0.5,
                    )

                db.refresh(frame)
                self.assertEqual(len(retrieved), 1)
                self.assertEqual(retrieved[0]["frame_id"], frame_id)
                self.assertEqual(
                    retrieved[0]["ocr_text"],
                    "Binary search halves the sorted list.",
                )
                self.assertEqual(
                    retrieved[0]["visual_description"],
                    "A diagram shows the binary search process.",
                )
                self.assertTrue(frame.embedding)
                self.assertEqual(frame.description_status, "ready")
                self.assertEqual(frame.ocr_status, "ready")
                self.assertEqual(len(embedded_texts), 2)
                self.assertIn("Binary search halves the sorted list.", embedded_texts[0])
                self.assertIn("A diagram shows the binary search process.", embedded_texts[0])
                self.assertFalse(Path(frame.file_path).exists())
            finally:
                db.close()
                engine.dispose()

    def test_frame_deleted_during_indexing_does_not_poison_session(self):
        with tempfile.TemporaryDirectory(prefix="rag-frame-index-test-") as temp_dir:
            database_path = Path(temp_dir) / "test.sqlite"
            engine = create_engine(f"sqlite:///{database_path}", connect_args={"timeout": 5})
            with engine.connect() as connection:
                connection.exec_driver_sql("PRAGMA journal_mode=WAL")
            Base.metadata.create_all(engine)
            session_factory = sessionmaker(bind=engine, autoflush=False)
            db = session_factory()
            concurrent_db = session_factory()

            frame_path = Path(temp_dir) / "frame_0001.jpg"
            retained_frame_path = Path(temp_dir) / "frame_0002.jpg"
            described_frame_path = Path(temp_dir) / "frame_0003.jpg"
            frame_path.write_bytes(b"test frame")
            retained_frame_path.write_bytes(b"retained test frame")
            described_frame_path.write_bytes(b"described test frame")
            video = Video(
                title="Concurrent frame test",
                filename="video.mp4",
                file_path=str(Path(temp_dir) / "video.mp4"),
                file_size=1,
                mime_type="video/mp4",
            )
            db.add(video)
            db.flush()
            video_id = video.id
            db.add_all([
                VideoFrame(
                    video_id=video_id,
                    frame_index=1,
                    timestamp=0,
                    timestamp_formatted="00:00",
                    filename=frame_path.name,
                    file_path=str(frame_path),
                    ocr_status="skipped",
                ),
                VideoFrame(
                    video_id=video_id,
                    frame_index=2,
                    timestamp=10,
                    timestamp_formatted="00:10",
                    filename=retained_frame_path.name,
                    file_path=str(retained_frame_path),
                    visual_description="Existing slide description",
                    ocr_status="skipped",
                    description_status="ready",
                ),
                VideoFrame(
                    video_id=video_id,
                    frame_index=3,
                    timestamp=20,
                    timestamp_formatted="00:20",
                    filename=described_frame_path.name,
                    file_path=str(described_frame_path),
                    ocr_status="skipped",
                ),
            ])
            db.commit()
            deleted_frame_id = (
                db.query(VideoFrame.id)
                .filter(VideoFrame.video_id == video_id, VideoFrame.frame_index == 1)
                .scalar()
            )
            retained_frame_id = (
                db.query(VideoFrame.id)
                .filter(VideoFrame.video_id == video_id, VideoFrame.frame_index == 2)
                .scalar()
            )
            described_frame_id = (
                db.query(VideoFrame.id)
                .filter(VideoFrame.video_id == video_id, VideoFrame.frame_index == 3)
                .scalar()
            )

            def delete_frame_during_description(path, ocr_text):
                if Path(path).name == frame_path.name:
                    concurrent_db.query(VideoFrame).filter(
                        VideoFrame.id == deleted_frame_id
                    ).delete(synchronize_session=False)
                    concurrent_db.commit()
                return "A lecture slide"

            frames_root_patch = patch(
                "app.services.rag_service.settings.FRAMES_DIR",
                temp_dir,
            )
            frames_root_patch.start()
            try:
                with patch(
                    "app.services.rag_service.describe_educational_frame",
                    side_effect=delete_frame_during_description,
                ), patch(
                    "app.services.rag_service.embedding_service.generate_embeddings",
                    return_value=[_vector(offset=0), _vector(offset=1)],
                ):
                    indexed_frames = rag_service.index_video_frames(video_id, db)

                self.assertEqual(len(indexed_frames), 2)
                self.assertEqual(indexed_frames[0].id, retained_frame_id)
                self.assertEqual(
                    indexed_frames[0].visual_description,
                    "Existing slide description",
                )
                self.assertEqual(
                    deserialize_embedding(
                        indexed_frames[0].embedding,
                        "Visual description: Existing slide description",
                    ),
                    _vector(offset=0),
                )
                self.assertEqual(indexed_frames[1].id, described_frame_id)
                self.assertEqual(
                    indexed_frames[1].visual_description,
                    "A lecture slide",
                )
                self.assertEqual(
                    deserialize_embedding(
                        indexed_frames[1].embedding,
                        "Visual description: A lecture slide",
                    ),
                    _vector(offset=1),
                )
                self.assertTrue(db.is_active)
                self.assertEqual(
                    db.execute(select(VideoFrame.id)).scalars().all(),
                    [retained_frame_id, described_frame_id],
                )
            finally:
                frames_root_patch.stop()
                db.close()
                concurrent_db.close()
                engine.dispose()


if __name__ == "__main__":
    unittest.main()
