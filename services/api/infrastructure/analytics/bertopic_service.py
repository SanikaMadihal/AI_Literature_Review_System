from __future__ import annotations
import os
import pickle
import uuid
from pathlib import Path
from typing import Any, Dict, List
import numpy as np

from services.api.domain.entities.theme import Theme
from services.api.infrastructure.embeddings.bge_m3_service import BGEM3Service
from shared.config import Settings
from shared.logging import get_logger

logger = get_logger("infrastructure.analytics.bertopic_service")


class FallbackTopicModel:
    """Robust fallback topic model using scikit-learn when BERTopic is offline or fails."""

    def __init__(self, n_topics: int = 3) -> None:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.cluster import KMeans

        self.n_topics = n_topics
        self.vectorizer = TfidfVectorizer(stop_words="english", max_features=1000)
        self.kmeans = KMeans(n_clusters=n_topics, random_state=42, n_init="auto")
        self.topic_keywords_: dict[int, list[str]] = {}
        self.topic_sizes_: dict[int, int] = {}
        self.topics_: list[int] = []
        self.vocab_: list[str] = []
        self.fitted_ = False

    def fit_transform(self, texts: list[str], embeddings: Any = None) -> tuple[list[int], None]:
        from sklearn.cluster import KMeans
        from collections import Counter

        if len(texts) < self.n_topics:
            self.n_topics = max(1, len(texts))
            self.kmeans = KMeans(n_clusters=self.n_topics, random_state=42, n_init="auto")

        X = self.vectorizer.fit_transform(texts)
        self.vocab_ = list(self.vectorizer.get_feature_names_out())

        self.topics_ = [int(x) for x in self.kmeans.fit_predict(X)]

        # Find top terms per cluster
        centroids = self.kmeans.cluster_centers_
        for i in range(self.n_topics):
            centroid = centroids[i]
            top_indices = np.argsort(centroid)[::-1][:10]
            self.topic_keywords_[i] = [
                self.vocab_[idx] for idx in top_indices if idx < len(self.vocab_)
            ]

        counts = Counter(self.topics_)
        for i in range(self.n_topics):
            self.topic_sizes_[i] = counts.get(i, 0)

        self.fitted_ = True
        return self.topics_, None

    def transform(self, texts: list[str]) -> list[int]:
        if not self.fitted_:
            raise ValueError("FallbackTopicModel not fitted yet.")
        X = self.vectorizer.transform(texts)
        return [int(x) for x in self.kmeans.predict(X)]

    def get_topic(self, topic_id: int) -> list[tuple[str, float]]:
        keywords = self.topic_keywords_.get(topic_id, [])
        return [(word, 1.0 - (idx * 0.1)) for idx, word in enumerate(keywords)]

    def get_topic_info(self) -> list[dict[str, Any]]:
        info = []
        for i in range(self.n_topics):
            kws = self.topic_keywords_.get(i, [])
            label = f"{i}_" + "_".join(kws[:3])
            info.append({
                "Topic": i,
                "topic": i,
                "Name": label,
                "label": label,
                "Count": self.topic_sizes_.get(i, 0),
                "size": self.topic_sizes_.get(i, 0),
                "Keywords": kws,
                "keywords": kws
            })
        return info

    def get_dynamic_topics(self, texts: list[str], timestamps: list[int]) -> list[dict[str, Any]]:
        doc_topics = self.transform(texts)
        counts = {}
        for topic, year in zip(doc_topics, timestamps):
            counts[(topic, year)] = counts.get((topic, year), 0) + 1

        records = []
        for (topic, year), freq in counts.items():
            records.append({
                "topic": topic,
                "year": year,
                "frequency": freq,
                "words": ", ".join(self.topic_keywords_.get(topic, [])[:5])
            })
        return records


class BERTopicService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()
        self.embed_service = BGEM3Service()
        self.model: Any = None
        self._fitted = False
        self._load_from_disk()

    def _get_model_file_path(self) -> Path:
        dir_path = Path(self.settings.bertopic_model_dir)
        dir_path.mkdir(parents=True, exist_ok=True)
        return dir_path / "bertopic_model.pkl"

    def _load_from_disk(self) -> None:
        path = self._get_model_file_path()
        if path.exists():
            try:
                with open(path, "rb") as f:
                    self.model = pickle.load(f)
                self._fitted = True
                logger.info("bertopic.loaded_from_disk", path=str(path))
            except Exception as e:
                logger.warning("bertopic.load_failed", path=str(path), error=str(e))

    def _save_to_disk(self) -> None:
        path = self._get_model_file_path()
        try:
            with open(path, "wb") as f:
                pickle.dump(self.model, f)
            logger.info("bertopic.saved_to_disk", path=str(path))
        except Exception as e:
            logger.error("bertopic.save_failed", path=str(path), error=str(e))

    def fit(self, texts: list[str], paper_ids: list[str]) -> list[Theme]:
        """Fits topic modeling on text corpus and returns parsed Theme list."""
        if not texts:
            logger.warning("bertopic.fit.empty_corpus")
            return []

        logger.info("bertopic.fit.started", doc_count=len(texts))

        # Check if we should fall back immediately due to small corpus size
        use_fallback = len(texts) < 10

        if not use_fallback:
            try:
                from bertopic import BERTopic
                from bertopic.backend import BaseEmbedder

                # Reuse pre-calculated embeddings from BGEM3Service via backend wrapper
                class BGEM3Backend(BaseEmbedder):
                    def __init__(self, service: BGEM3Service) -> None:
                        super().__init__()
                        self.service = service

                    def embed(self, documents: list[str], verbose: bool = False) -> np.ndarray:
                        return np.array(self.service.embed_texts(documents))

                embedder = BGEM3Backend(self.embed_service)
                # Initialize BERTopic with our custom embedder to prevent redownloading bge-m3
                self.model = BERTopic(embedding_model=embedder)
                embeddings = np.array(self.embed_service.embed_texts(texts))
                topics, _ = self.model.fit_transform(texts, embeddings)
                self._fitted = True
                logger.info("bertopic.fitted_real_model")
            except Exception as err:
                logger.warning("bertopic.fit_real_failed.falling_back", error=str(err))
                use_fallback = True

        if use_fallback:
            # Fall back to scikit-learn based clustering
            self.model = FallbackTopicModel(n_topics=min(5, max(2, len(texts) // 3)))
            topics, _ = self.model.fit_transform(texts)
            self._fitted = True
            logger.info("bertopic.fitted_fallback_model")

        self._save_to_disk()

        # Build list of Theme entities
        from collections import Counter
        topic_counts = Counter(topics)

        themes = []
        for topic_id in sorted(topic_counts.keys()):
            if topic_id == -1:
                # Skip outliers in real BERTopic, or handle them
                continue

            # Get keywords
            if isinstance(self.model, FallbackTopicModel):
                kws = self.model.topic_keywords_.get(topic_id, [])
            else:
                raw_kws = self.model.get_topic(topic_id) or []
                kws = [word for word, _ in raw_kws[:10]]

            # Fallback for label description
            label = f"Theme {topic_id}: " + ", ".join(kws[:3])
            themes.append(
                Theme(
                    id=str(uuid.uuid4()),
                    label=label,
                    keywords=kws,
                    description=f"Auto-generated theme from topic {topic_id}",
                    paper_count=topic_counts[topic_id]
                )
            )

        return themes

    def transform(self, texts: list[str]) -> list[int]:
        """Assigns topic IDs to new texts using the fitted model."""
        if not self._fitted or self.model is None:
            raise ValueError("BERTopicService has not been fitted or loaded yet.")

        if isinstance(self.model, FallbackTopicModel):
            return self.model.transform(texts)
        else:
            embeddings = np.array(self.embed_service.embed_texts(texts))
            topics, _ = self.model.transform(texts, embeddings)
            return [int(t) for t in topics]

    def get_topic_info(self) -> list[dict[str, Any]]:
        """Returns topic info details: topic number, label, size, keywords."""
        if not self._fitted or self.model is None:
            return []

        if isinstance(self.model, FallbackTopicModel):
            return self.model.get_topic_info()
        else:
            import pandas as pd
            info_df = self.model.get_topic_info()
            info_list = []
            for _, row in info_df.iterrows():
                topic_num = int(row["Topic"])
                kws = list(row.get("Representation", []))
                label = str(row["Name"])
                count = int(row["Count"])
                info_list.append({
                    "Topic": topic_num,
                    "topic": topic_num,
                    "Name": label,
                    "label": label,
                    "Count": count,
                    "size": count,
                    "Keywords": kws,
                    "keywords": kws
                })
            return info_list

    def get_dynamic_topics(self, texts: list[str], timestamps: list[int]) -> dict[str, Any]:
        """Returns dynamic topics over time trend data."""
        if not self._fitted or self.model is None:
            return {"topics_over_time": []}

        if isinstance(self.model, FallbackTopicModel):
            records = self.model.get_dynamic_topics(texts, timestamps)
            return {"topics_over_time": records}
        else:
            try:
                # Retrieve document topics
                topics = self.model.topics_
                df_tot = self.model.topics_over_time(texts, timestamps, topics=topics)
                records = []
                for _, row in df_tot.iterrows():
                    records.append({
                        "topic": int(row["Topic"]),
                        "year": int(row["Timestamp"]),
                        "frequency": int(row["Frequency"]),
                        "words": str(row["Words"])
                    })
                return {"topics_over_time": records}
            except Exception as e:
                logger.error("bertopic.get_dynamic_topics_failed.falling_back", error=str(e))
                # Fallback to simple calculation
                fallback = FallbackTopicModel()
                fallback.vectorizer = self.model.vectorizer
                fallback.fitted_ = True
                fallback.topic_keywords_ = {
                    t: [word for word, _ in self.model.get_topic(t)[:10]]
                    for t in set(self.model.topics_) if t != -1
                }
                # Mock transform
                def mock_transform(docs):
                    return self.model.topics_
                fallback.transform = mock_transform
                return {"topics_over_time": fallback.get_dynamic_topics(texts, timestamps)}
