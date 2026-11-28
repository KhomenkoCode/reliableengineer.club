from enum import Enum


class PostRejectReason(Enum):
    ad = "ad"
    bias = "bias"
    chat = "chat"
    design = "design"
    draft = "draft"
    duplicate = "duplicate"
    dyor = "dyor"
    false_dilemma = "false_dilemma"
    github = "github"
    hot = "hot"
    inside = "inside"
    self = "self"
    title = "title"
    tldr = "tldr"
    tldr_link = "tldr_link"
    value = "value"


REJECT_POST_REASONS = {
    "post": [
        ("title", "Bad title"),
        ("inside", "Too little personal experience"),
        ("value", "Unclear value to the Club"),
        ("design", "Poorly formatted"),
        # TODO: AI slop
    ],
    "event": [
        ("title", "Bad title"),
        ("design", "Event description incomplete"),
    ],
    "guide": [
        ("title", "Bad title"),
        ("design", "Guide incomplete"),
    ],
    "thread": [
        ("title", "Bad title"),
        ("design", "Thread incomplete"),
        ("duplicate", "Duplicate"),
    ],
    "question": [
        ("title", "Bad title"),
        ("chat", "Better suited for a chat"),
        ("dyor", "No research, too short"),
        ("hot", "Provocation/flame war"),
        ("duplicate", "Duplicate"),
    ],
    "link": [
        ("tldr_link", "Description too short"),
        ("self", "Self-promotion link"),
        ("value", "Useless/unclear"),
    ],
    "battle": [
        ("hot", "Flame war"),
        ("false_dilemma", "False dilemma"),
        ("duplicate", "Duplicate"),
        ("bias", "Biased toward one option"),
    ],
    "project": [
        ("design", "Project description incomplete"),
        ("ad", "Looks like an ad"),
        ("inside", "No insights or experience"),
        # TODO: AI slop project
    ],
    "request": [
        ("title", "Bad title"),
        ("tldr", "Too little description"),
        ("duplicate", "Duplicate"),
    ],
}
