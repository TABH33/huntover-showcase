import re
from enum import StrEnum


class AnswerTopic(StrEnum):
    SALARY = "salary"
    AVAILABILITY = "availability"
    MOTIVATION = "motivation"
    EXPERIENCE = "experience"
    OTHER = "other"


TOPIC_PATTERNS = {
    AnswerTopic.SALARY: re.compile(
        r"salary|remuneration|compensation|pay expectation|expected pay|rate of pay", re.I
    ),
    AnswerTopic.AVAILABILITY: re.compile(
        r"notice period|availab|start date|when (can|could) you start|commence", re.I
    ),
    AnswerTopic.MOTIVATION: re.compile(
        r"why (do you want|are you interested|us\b|this (company|role))"
        r"|what (attracts|interests|excites|draws)|motivat|why .{0,30}(join|work (for|at|with))",
        re.I,
    ),
    AnswerTopic.EXPERIENCE: re.compile(
        r"years?.{0,15}experience|how (many|long).{0,40}(experience|years)"
        r"|experience (with|in|using)",
        re.I,
    ),
}


def classify_question(question: str) -> AnswerTopic:
    for topic, pattern in TOPIC_PATTERNS.items():
        if pattern.search(question):
            return topic
    return AnswerTopic.OTHER


def question_key(question: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", question.lower().replace("'", "")))
