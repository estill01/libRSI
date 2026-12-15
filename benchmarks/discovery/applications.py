"""Application-side measurements. No scorer or final entity enters the proposal interface."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from random import Random
from time import perf_counter_ns
from typing import Any, ClassVar

import numpy as np

from librsi.identity import digest

from .evidence import Record

type Training = Mapping[str, Any]


class Application:
    """Each instance receives only training examples and public reference material."""

    methods: ClassVar[tuple[str, ...]]
    expert: ClassVar[tuple[str, ...]]
    alternative: ClassVar[tuple[str, ...]]
    design: ClassVar[str]
    routing: ClassVar[str]

    def __init__(self, training: Training, shared: Any) -> None:
        self.training = training
        self.shared = shared
        self.preparation: Record = {
            "training_groups": len(training),
            "training_root": digest(sorted(training)),
        }

    def evaluate(self, method: str, identity: str, item: Any, seed: int) -> Record:
        raise NotImplementedError


def relevance(ranking: Sequence[str], relevant: Sequence[str]) -> Record:
    """Unjudged results count as nonrelevant, including an empty ranking."""
    truth = set(relevant)
    if not truth or len(set(ranking)) != len(ranking):
        raise ValueError("need judgments and unique results")
    ideal = sum(1 / math.log2(i + 2) for i in range(min(10, len(truth))))
    hits = [i for i, v in enumerate(ranking[:10]) if v in truth]
    return dict(
        score=sum(1 / math.log2(i + 2) for i in hits) / ideal,
        recall=len(hits) / len(truth),
        hits=hits,
        relevant=len(truth),
        ranking=list(ranking[:10]),
        no_hit=not hits,
    )


def _terms(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]{2,}", text.lower())


class Retrieval(Application):
    methods = ("base", "short", "long", "character", "fusion", "expand", "route")
    expert = ("base", "short", "long")
    alternative = ("character",)
    design = "fusion"
    routing = "route"

    def __init__(self, training: Training, shared: Mapping[str, str]) -> None:
        super().__init__(training, shared)
        begin = perf_counter_ns()
        self.names = sorted(shared)
        self.docs = [_terms(shared[name]) for name in self.names]
        self.length = np.array([len(tokens) for tokens in self.docs], dtype=float)
        self.postings: dict[str, dict[int, int]] = defaultdict(dict)
        for i, tokens in enumerate(self.docs):
            for term, freq in Counter(tokens).items():
                self.postings[term][i] = freq
        self.preparation["bm25_index_ns"] = perf_counter_ns() - begin
        self.matrix: Any = None
        self.preparation.update(
            documents=len(self.names), corpus="scipy.special", judgments="authored-see-also"
        )
        self.expansion: dict[str, tuple[str, ...]] = {}

    def prepare(self, method: str) -> None:
        if self.matrix is not None or method not in ("character", "fusion", "route"):
            return
        from sklearn.feature_extraction.text import TfidfVectorizer  # type: ignore[import-untyped]

        begin = perf_counter_ns()
        self.matrix = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit_transform(
            [self.shared[k] for k in self.names]
        )
        self.preparation["character_index_ns"] = perf_counter_ns() - begin

    def _expand(self, tokens: list[str]) -> list[str]:
        # Acquire term associations from other public descriptions, never from judgments.
        if not self.expansion:
            for term, posting in self.postings.items():
                related = Counter(
                    word
                    for i in posting
                    for word in self.docs[i]
                    if word != term and 2 <= len(self.postings[word]) <= 30
                )
                self.expansion[term] = tuple(w for w, _ in related.most_common(2))
        return tokens + [r for w in tokens if len(self.postings[w]) < 10 for r in self.expansion[w]]

    def _bm25(self, tokens: list[str], k: float, b: float) -> np.ndarray:
        n = len(self.docs)
        norm = k * (1 - b + b * self.length / self.length.mean())
        scores = np.zeros(n)
        for term in tokens:
            posting = self.postings[term]
            idf = math.log((n + 1) / (len(posting) + 0.5))
            for i, tf in posting.items():
                scores[i] += idf * tf * (k + 1) / (tf + norm[i])
        return scores

    def evaluate(self, method: str, identity: str, item: Any, seed: int) -> Record:
        self.prepare(method)
        start = perf_counter_ns()
        index = self.names.index(identity)
        query = self.docs[index]
        chosen = ("character" if len(query) < 20 else "base") if method == "route" else method
        if chosen == "expand":
            query = self._expand(query)
        k, b = {"short": (0.65, 0.25), "long": (2, 0.9)}.get(chosen, (1.2, 0.75))
        scores = self._bm25(query, k, b) if chosen != "character" else np.zeros(len(self.names))
        if chosen in ("character", "fusion"):
            similarities = (self.matrix @ self.matrix[index].T).toarray().reshape(-1)
            scores = scores / max(1, float(scores.max())) + similarities
        scores[index] = -1
        ranking = [self.names[i] for i in np.argsort(-scores, kind="stable")[:10] if scores[i] > 0]
        query_ns = perf_counter_ns() - start
        return {
            **relevance(ranking, item),
            "judgments": item,
            "query_ns": query_ns,
            "route": chosen,
        }


def _tokens(syntax: str, words: str, method: str) -> list[str]:
    receiver = syntax.split()[0]
    if method == "receiver":
        return ["object=" + receiver]
    prompt = syntax.split()
    if method != "syntax":
        prompt += words.split()[: (4 if method == "short" else 32)]
    return [
        *("token=" + t for t in prompt),
        *("pair=" + a + "." + b for a, b in zip(prompt, prompt[1:], strict=False)),
        "object=" + receiver,
    ]


class Completion(Application):
    """A local conditional n-gram model for masked API completion.

    The model estimates P(method | prompt) with Laplace-smoothed multinomial
    likelihoods. The answer file is unseen. The syntax checker only compiles.
    """

    methods = ("base", "syntax", "short", "full", "rerank", "route")
    expert = ("syntax", "short", "full")
    alternative = ("rerank",)
    design = "rerank"
    routing = "route"

    def __init__(self, training: Training, shared: Any) -> None:
        super().__init__(training, shared)
        begin = perf_counter_ns()
        labels: Counter[str] = Counter()
        counts: dict[str, Counter[str]] = defaultdict(Counter)
        self.valid: dict[str, set[str]] = defaultdict(set)
        for rows in training.values():
            for syntax, words, label in rows:
                labels[label] += 1
                self.valid[syntax.split()[0]].add(label)
                for token in _tokens(syntax, words, "full"):
                    counts[token][label] += 1
        self.labels = sorted(labels)
        self.priors = np.log([labels[k] / labels.total() for k in self.labels])
        reverse = {key: i for i, key in enumerate(self.labels)}
        totals = np.zeros(len(self.labels))
        self.log_counts: dict[str, tuple[list[int], np.ndarray]] = {}
        for token, histogram in counts.items():
            indices = [reverse[k] for k in histogram]
            totals[indices] += np.array(list(histogram.values()))
            self.log_counts[token] = (indices, np.log1p(list(histogram.values())))
        self.log_normalizer = np.log(totals + len(counts))
        self.preparation.update(
            model="masked-method-multinomial-1",
            training_tokens=int(totals.sum()),
            training_calls=labels.total(),
            classes=len(labels),
            fit_ns=perf_counter_ns() - begin,
            model_root=digest({token: dict(hist) for token, hist in counts.items()}),
        )

    def infer(self, prompt: list[str], allowed: set[str] | None = None) -> tuple[str, float]:
        scores = self.priors.copy()
        for token in prompt:
            if token in self.log_counts:
                ids, delta = self.log_counts[token]
                scores[ids] += delta
                scores -= self.log_normalizer
        if allowed:
            scores[[key not in allowed for key in self.labels]] = -np.inf
        best = int(scores.argmax())
        return self.labels[best], float(1 / np.exp(scores - scores[best]).sum())

    def evaluate(self, method: str, identity: str, item: Any, seed: int) -> Record:
        # Each seed samples one distinct source context, with replacement in
        # small files. Analysis keeps the file as the independent unit.
        syntax, words, answer = Random(digest([identity, seed])).choice(item)
        begin = perf_counter_ns()
        receiver = syntax.split()[0]
        mode = {"base": "receiver", "route": "short"}.get(method, method)
        prompt = _tokens(syntax, words, mode)
        prediction, confidence = self.infer(
            prompt, self.valid.get(receiver) if method == "rerank" else None
        )
        escalate = method == "route" and confidence < 0.65
        tokens = len(prompt) + 1
        if escalate:
            prompt = _tokens(syntax, words, "full")
            prediction, confidence = self.infer(prompt, self.valid.get(receiver))
            tokens += len(prompt) + 1
        failure = False
        try:
            compile(f"{receiver}.{prediction}()", "<masked-call>", "eval")
        except (SyntaxError, ValueError):
            failure = True
        return dict(
            score=int(not failure and prediction == answer),
            tokens=tokens,
            calls=1 + int(escalate),
            escalated=escalate,
            tool_failure=failure,
            provider="local-fit",
            task=digest([syntax, words]),
            predicted=digest(prediction),
            expected=digest(answer),
            confidence=confidence,
            latency_ns=perf_counter_ns() - begin,
        )


class Predictive(Application):
    methods = ("base", "regularized", "balanced", "loose", "forest", "deep", "voting", "route")
    expert = ("regularized", "balanced", "loose")
    alternative = ("forest", "deep")
    design = "voting"
    routing = "route"

    def __init__(self, training: Training, shared: Any) -> None:
        super().__init__(training, shared)
        self.models: dict[tuple[str, int, str], Any] = {}
        self.preparation["fits"] = {}
        self._sealed = False

    def seal(self) -> None:
        """Final-panel inference can reuse only the models fitted before selection."""
        self._sealed = True

    def fit(self, method: str, seed: int, group: str) -> Any:
        from sklearn.ensemble import RandomForestClassifier  # type: ignore[import-untyped]
        from sklearn.linear_model import LogisticRegression  # type: ignore[import-untyped]
        from sklearn.naive_bayes import GaussianNB  # type: ignore[import-untyped]
        from sklearn.pipeline import make_pipeline  # type: ignore[import-untyped]
        from sklearn.preprocessing import StandardScaler  # type: ignore[import-untyped]

        key = method, seed, group
        if key in self.models:
            return self.models[key]
        if self._sealed:
            raise PermissionError("cannot fit a sealed predictive pipeline")
        begin = perf_counter_ns()
        # Training features and targets originate solely from the registered
        # training partition. Pipelines fit every transformation within it.
        subset = {k: r for k, r in self.training.items() if r[0] == group}
        if method == "base":
            model = GaussianNB()
        elif method in self.alternative:
            model = RandomForestClassifier(
                n_estimators=32,
                max_depth=4 if method == "forest" else None,
                random_state=seed,
                n_jobs=1,
            )
        else:
            model = make_pipeline(
                StandardScaler(),
                LogisticRegression(
                    alpha={"regularized": 20.0, "balanced": 1.0, "loose": 0.1}[method],
                    random_state=seed,
                    max_iter=500,
                ),
            )
        model.fit([r[1] for r in subset.values()], [r[2] for r in subset.values()])
        self.models[key] = model
        self.preparation["fits"]["/".join(map(str, key))] = dict(
            root=digest(sorted(subset)), ns=perf_counter_ns() - begin
        )
        return model

    def prepare(self, method: str, seeds: Sequence[int]) -> None:
        methods = ("balanced", "deep") if method in ("route", "voting") else (method,)
        for candidate in methods:
            for seed in seeds:
                for group in ("wine", "diagnostic"):
                    self.fit(candidate, seed, group)

    def evaluate(self, method: str, identity: str, item: Any, seed: int) -> Record:
        if identity in self.training:
            raise ValueError("prediction request overlaps fitted entities")
        group, features, target = item
        start = perf_counter_ns()
        primary = "balanced" if method in ("voting", "route") else method
        model = self.models[primary, seed, group]
        probs = model.predict_proba([features])[0]
        second = method == "voting" or (method == "route" and max(probs) < 0.8)
        if second:
            probs = (probs + self.models["deep", seed, group].predict_proba([features])[0]) / 2
        elapsed = perf_counter_ns() - start
        truth = model.classes_ == target
        loss = float(np.sum((probs - truth) ** 2) / 2)
        correct = bool(truth[int(probs.argmax())])
        return dict(
            score=max(0, 1 - loss),
            correct=correct,
            confidence=float(max(probs)),
            subgroup=group,
            inference_ns=elapsed,
            escalated=bool(second),
            squared_error=loss,
            probabilities=probs.tolist(),
            actual=int(truth.argmax()),
        )
