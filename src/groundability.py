import re


ALIASES = {
    "listed": {"price", "catalogue", "catalog"},
    "delivery": {"arrive", "shipping", "order"},
    "time": {"day", "working", "arrival"},
    "warranty": {"warranty", "guarantee"},
    "coverage": {"cover", "covered", "defect"},
    "damage": {"damaged", "defect"},
    "report": {"notify"},
    "reporting": {"report", "notify"},
    "approval": {"approve", "decline"},
    "annual": {"calendar", "year"},
    "allowance": {"days", "paid", "personal"},
    "carryover": {"carry", "over"},
}


GENERIC_WORDS = {
    "a", "an", "and", "are", "about", "can", "for", "from", "how",
    "in", "is", "it", "of", "on", "or", "the", "to", "what", "when",
    "which", "who", "why", "with",
}


def terms(text):
    raw = {
        word
        for word in re.findall(r"[a-z0-9]+", text.lower())
        if word not in GENERIC_WORDS
    }

    normalized = set()
    for word in raw:
        if word.endswith("ies"):
            word = word[:-3] + "y"
        elif word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        normalized.add(word)

    return normalized


def topic_supported(topic_terms, document_terms):
    for term in topic_terms:
        variants = {term} | ALIASES.get(term, set())
        if not variants.intersection(document_terms):
            return False
    return bool(topic_terms)


def check_groundability(requirements, documents):
    document_text = "\n".join(doc["text"].lower() for doc in documents)
    document_terms = terms(document_text)

    negative_sentences = [
        sentence.lower()
        for sentence in re.split(r"(?<=[.!?])\s+", document_text)
        if "does not explain" in sentence.lower()
        or "not covered" in sentence.lower()
    ]

    results = []
    topics = requirements.get("must_answer_topics", "")

    for topic in topics.split(","):
        topic = topic.strip().removeprefix("and ").strip()
        if not topic:
            continue

        topic_terms = terms(topic)
        specific_terms = topic_terms - {"leave", "policy", "topic"}

        excluded = any(
            specific_terms and specific_terms.intersection(terms(sentence))
            for sentence in negative_sentences
        )

        if excluded:
            status = "unsupported"
            reason = "The documents explicitly say this topic is not covered."
        elif topic_supported(topic_terms, document_terms):
            status = "supported"
            reason = "Each topic term or a recognized variant was found in the documents."
        else:
            status = "needs_review"
            reason = "The documents do not clearly cover every term in this topic."

        results.append({
            "topic": topic,
            "status": status,
            "reason": reason,
        })

    return results